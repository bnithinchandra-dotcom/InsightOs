"""Diagnostic specialist invocation on a previously persisted synthetic result."""
import json,time
from app.database import SessionLocal
from app.models.eda_analysis import EDAAnalysis
from app.agent.config import get_agent_settings
from app.agent.providers import OllamaProvider
from app.agent.model_router import AgentModelRouter
from app.agent.specialist_agents import AnalyticsInterpretationInput,run_analytics_interpretation
with SessionLocal() as session:
 record=session.get(EDAAnalysis,13)
 assert record.dataset_id==21 and record.file_id==21 and record.status=='Completed'
 result=record.result
 provenance=record.provenance
 fingerprint=next(x['sha256'] for x in provenance['inputs'] if x['kind']=='source')
 assert fingerprint
 evidence=AnalyticsInterpretationInput(execution_id=str(record.id),operation='run_eda_analysis',dataset_id=record.dataset_id,file_id=record.file_id,source_fingerprint=fingerprint,result=result)
 settings=get_agent_settings()
 router=AgentModelRouter(settings=settings,provider=OllamaProvider(settings))
 output=dict(type='diagnostic specialist invocation against persisted synthetic EDA',analysis_id=record.id,provenance=provenance)
 start=time.perf_counter()
 try:
  response,model=run_analytics_interpretation(router,objective='Interpret the Pearson correlation.',workflow_id='4c92db441b1553ec30f1d1d4b0bfaf94',conversation_id=None,evidence=evidence,references=[dict(type='eda_analysis',id=record.id,dataset_id=21,file_id=21)])
  output.update(status='completed',model=model,result=response.model_dump(mode='json'))
 except Exception as exc:
  output.update(status='failed',exception=type(exc).__name__,code=getattr(exc,'code',None))
 output['seconds']=time.perf_counter()-start
 print(json.dumps(output))
