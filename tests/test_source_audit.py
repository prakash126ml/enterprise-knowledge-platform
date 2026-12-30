import hashlib,json
from knowledge_platform.source_audit import audit_sources

def test_current_source_hash(tmp_path,bank):
    a=tmp_path/'ledger'; b=tmp_path/'worker'; a.mkdir(); b.mkdir()
    path=a/'file.sql'; path.write_text('SELECT 1;')
    bank['source_manifest']={'ledger/file.sql':hashlib.sha256(path.read_bytes()).hexdigest()}
    config=tmp_path/'config.json'; config.write_text(json.dumps({'project_id':'banking','repositories':[{'id':'ledger','path':'ledger'},{'id':'worker','path':'worker'}]}))
    assert audit_sources(bank,config)['passed']
    path.write_text('SELECT 2;'); assert audit_sources(bank,config)['issues'][0]['status']=='changed'
    path.unlink(); assert audit_sources(bank,config)['issues'][0]['status']=='missing_or_unreadable'
