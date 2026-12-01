"""New replay utility derived from original exported experiment metadata.
Default writes a plan. --execute requires an already populated reconstruction database.
No raw-data ingestion is performed. Only this run's GDS catalogue objects are removed.
"""
import argparse
import json
from datetime import datetime, timezone
from getpass import getpass
from pathlib import Path
from uuid import uuid4
from audit_multiseed import ROOT, audit

EVIDENCE=ROOT/'evidence/multiseed'

def build_plan(prefix):
    plan=json.loads((EVIDENCE/'experiment-plan.json').read_text())
    result=[]
    for scenario, spec in plan['scenarios'].items():
        graph=prefix+'_'+scenario
        nodes=['BaselineReport','BaselineGroup']+spec['labels']
        rels={name:{'orientation':'UNDIRECTED'} for name in ['HAS_APT_GROUP']+spec['relationships']}
        jobs=[]
        for seed in plan['seeds']:
            for model,(procedure,parameters) in plan['candidates'].items():
                original=json.loads((EVIDENCE/f'{scenario}-{model}-seed-{seed}.json').read_text())
                name=f'{prefix}_{scenario}_{model}_{seed}'
                config=dict(original['requestedConfiguration'],pipeline=name,modelName=name+'_model')
                jobs.append({'name':name,'seed':seed,'model':model,'procedure':procedure,
                             'parameters':parameters,'train':config,
                             'embedding':original['embeddingConfiguration'],
                             'split':original['splitConfiguration']})
        result.append({'scenario':scenario,'graph':graph,'nodes':nodes,'relationships':rels,
                       'expected_nodes':spec['nodes'],'expected_relationships':spec['edges'],'jobs':jobs})
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute',action='store_true')
    parser.add_argument('--uri',default='bolt://localhost:7687')
    parser.add_argument('--database',default='neo4j')
    parser.add_argument('--user',default='neo4j')
    parser.add_argument('--output',type=Path,default=ROOT/'runs')
    args=parser.parse_args()
    audit()
    prefix='replay_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')+'_'+uuid4().hex[:8]
    out=args.output/prefix;out.mkdir(parents=True,exist_ok=False)
    def save(name,value):
        (out/name).write_text(json.dumps(value,indent=2,default=str)+'\n',encoding='utf-8')
    plan=build_plan(prefix);save('plan.json',plan)
    if not args.execute:
        print('Plan saved:',out/'plan.json','No database connection or training.');return
    from neo4j import GraphDatabase
    with GraphDatabase.driver(args.uri,auth=(args.user,getpass('Neo4j password: '))) as driver:
        def query(cypher,**parameters):
            with driver.session(database=args.database) as session:
                return [r.data() for r in session.run(cypher,parameters)]
        driver.verify_connectivity()
        version=query('RETURN gds.version() AS version')[0]['version']
        if version!='2.6.0':raise RuntimeError('This replay targets GDS 2.6.0.')
        if len(query('CALL gds.model.list()'))>=3:
            raise RuntimeError('Model catalog full. Export and manage existing models before replay; none were removed.')
        for scenario in plan:
            graph_created=False
            try:
                projection=query('CALL gds.graph.project($name, $nodes, $rels, {readConcurrency:1})',
                    name=scenario['graph'],nodes=scenario['nodes'],rels=scenario['relationships'])
                graph_created=True;save(scenario['scenario']+'-projection.json',projection)
                record=projection[0]
                if (record['nodeCount'],record['relationshipCount']) != (scenario['expected_nodes'],scenario['expected_relationships']):
                    raise RuntimeError('Graph totals differ from recorded experiment. Training stopped.')
                for job in scenario['jobs']:
                    pipeline_created=False;model_created=False
                    try:
                        query('CALL gds.beta.pipeline.linkPrediction.create($name)',name=job['name']);pipeline_created=True
                        query('CALL gds.beta.pipeline.linkPrediction.configureSplit($name,$config)',name=job['name'],config=job['split'])
                        query('CALL gds.beta.pipeline.linkPrediction.addNodeProperty($name,"fastRP.mutate",$config)',name=job['name'],config=job['embedding'])
                        query('CALL gds.beta.pipeline.linkPrediction.addFeature($name,"HADAMARD",$config)',name=job['name'],config={'nodeProperties':[job['embedding']['mutateProperty']]})
                        query('CALL '+job['procedure']+'($name,$config)',name=job['name'],config=job['parameters'])
                        result=query('CALL gds.beta.pipeline.linkPrediction.train($graph,$config)',graph=scenario['graph'],config=job['train'])
                        model_created=True
                        save(job['name']+'-results.json',{'result':result,'configuration':job})
                        print('Saved',job['name'])
                    finally:
                        if model_created:query('CALL gds.model.drop($name)',name=job['train']['modelName'])
                        if pipeline_created:query('CALL gds.beta.pipeline.drop($name)',name=job['name'])
            finally:
                if graph_created:query('CALL gds.graph.drop($name)',name=scenario['graph'])
    print('Completed. Stored database data unchanged; new results:',out)

if __name__=='__main__':main()
