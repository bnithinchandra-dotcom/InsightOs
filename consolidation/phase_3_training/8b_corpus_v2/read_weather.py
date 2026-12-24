"""Read back only the weather experiment after its HTTP client deadline, inside the backend."""
import hashlib
import json
from sqlalchemy import text
from app.database import SessionLocal

csv="hour,rain_mm\n1,2\n2,0\n3,6\n4,4\n"
checksum=hashlib.sha256(csv.encode()).hexdigest()
with SessionLocal() as s:
    s.execute(text("SET TRANSACTION READ ONLY"))
    row=s.execute(text("""select w.id as workflow_id,w.status,w.error_code,w.completed_at,
        c.id as conversation_id,d.id as dataset_id,f.id as file_id,w.objective
        from projects p join datasets d on d.project_id=p.id join dataset_files f on f.dataset_id=d.id
        join conversations c on c.dataset_id=d.id join workflow_executions w on w.conversation_id=c.id
        where p.name='Synthetic weather' and d.name='weather' and f.checksum=:checksum
        and w.owner_user_id=p.user_id and w.objective like '%rain_mm%'"""),dict(checksum=checksum)).mappings().one()
    tasks=s.execute(text("""select id,task_key,agent,task_type,status,retry_count,max_retries,error_code,
        source_fingerprint,completed_at from workflow_tasks where workflow_id=:wid order by sequence"""),
        dict(wid=row["workflow_id"])).mappings().all()
    messages=s.execute(text("select id,sequence,role from conversation_messages where conversation_id=:cid order by sequence"),
                       dict(cid=row["conversation_id"])).mappings().all()
    print(json.dumps(dict(source_group="weather",split="train",source_sha256=checksum,csv=csv,
        client_evidence={"exception":"requests.exceptions.ReadTimeout","timeout_seconds":210},
        workflow=dict(**row,tasks=[dict(x) for x in tasks]),messages=[dict(x) for x in messages]),default=str))
