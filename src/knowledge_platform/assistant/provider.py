"""Explicitly opted-in OpenAI calls. Do not send raw code or business records."""
import json, os, time

class OpenAIProvider:
    def __init__(self, env_file='.env'):
        from dotenv import dotenv_values
        from openai import OpenAI
        cfg={**dotenv_values(env_file),**os.environ}
        if not cfg.get('OPENAI_API_KEY'): raise ValueError('Set OPENAI_API_KEY privately')
        self.model=cfg.get('OPENAI_MODEL') or 'gpt-4.1-mini'
        self.embedding_model=cfg.get('OPENAI_EMBEDDING_MODEL') or 'text-embedding-3-small'
        if self.embedding_model not in ('text-embedding-3-small','text-embedding-3-large'):
            raise ValueError('Use a supported text-embedding-3 model')
        self.client=OpenAI(api_key=cfg['OPENAI_API_KEY'], timeout=45, max_retries=1, base_url='https://api.openai.com/v1')
        self.usage=[]
    def plan_json(self, system, data, schema):
        return self.json(system, data, schema=schema)

    def json(self, system, data, schema=None):
        start=time.monotonic()
        response=self.client.chat.completions.create(model=self.model, messages=[{'role':'system','content':system},{'role':'user','content':json.dumps(data,ensure_ascii=False)}], response_format=({'type':'json_schema','json_schema':{'name':'investigation_plan','strict':True,'schema':schema}} if schema is not None else {'type':'json_object'}), max_completion_tokens=1500)
        u=response.usage
        self.usage.append({'operation':'chat','model':self.model,'input_tokens':u.prompt_tokens if u else None,'output_tokens':u.completion_tokens if u else None,'elapsed_ms':round((time.monotonic()-start)*1000)})
        choice = response.choices[0]
        if choice.finish_reason != 'stop' or getattr(choice.message, 'refusal', None) or not choice.message.content:
            raise ValueError('Incomplete or refused model response')
        return json.loads(choice.message.content)
    def embed(self, texts):
        start=time.monotonic()
        response=self.client.embeddings.create(model=self.embedding_model,input=texts,dimensions=1536,encoding_format='float')
        self.usage.append({'operation':'embedding','model':self.embedding_model,'input_tokens':response.usage.prompt_tokens if response.usage else None,'output_tokens':0,'elapsed_ms':round((time.monotonic()-start)*1000)})
        return [r.embedding for r in sorted(response.data,key=lambda r:r.index)]
