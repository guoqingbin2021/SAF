"""Execute real upstream parent/child methods on bounded, explicitly adapted fixtures."""
import ast,json,sys,csv,random,datetime,io,copy,__future__,contextlib,hashlib
from pathlib import Path
from types import SimpleNamespace as NS
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'delta'))
import evolve as ev
# Reviewed present-version fields. Do not consult the inferred plan here.
MASK={
8:'_paused _drain_waiters',12:'_heartbeat_reset_handle _need_heartbeat_reset _closed _heartbeat _loop _heartbeat_cb _req _pong_response_cb _send_heartbeat _heartbeat_when',
22:'connected _connection',28:'_current_consumer _ENVELOPE _header _content _buffer_ids _buffers _reconstruction_bytes _reconstruction_deadline',
42:'_epoch _starting_state_dict',70:'_routes_version _routes_prefix',74:'_routes_version',93:'_owns_scratch write_file',
130:'_tags_v1 _tagdata _tag_offsets',142:'existing_entries new_entries deleted_entries',191:'buffer encoding errors',
196:'_lock _live_stack',213:'_channel',219:'_channel _routing_cache',237:'middleware _unscheduled_rough_size',281:'_current_field_size max_part_size _field_value',
314:'_state _obj',316:'_start _stop _length',322:'_order',342:'response _auto_length content_length',
9:'_writer _buffer _encoding _compress _compress_cancelled _encoding_buffer',10:'_read_eof_chunk total_bytes total_compressed_bytes',
31:'_regen__it _regen__consumed _regen__done _regen__error _regen__error_tb',33:'charset env echo_stdin catch_exceptions capture',
36:'features _location_parser _feature _location_text _qualifier_seen _qualifier_key _qualifier_value _quoted _quote_open',
163:'_save_dirs _moves _manual_recovery',218:'n_bins subsample is_categorical known_categories random_state max_n_threads',
265:'distribution installation_dir editable_name src_root outputs',277:'connection sync_transaction nested _is_two_phase _begin_xid'}
HELP={12:['_reset_heartbeat','_cancel_pong_response_cb'],22:['close']}
class Box:
    def __init__(self,v):self.v=v;self.events=[]
    def __enter__(self):return self
    def __exit__(self,*a):pass
    def _loop_is_running(self):return False
    def close(self,*a):self.events.append('closed')
    def force_roundtrip(self):self.events.append('roundtrip')
    def time(self):return self.v
    def cancel(self):self.events.append('cancel')
    def done(self):return False
    def set_result(self,x):self.events.append('ready')
    def send(self,x):self.events.append('send')
    def disconnect(self):self.events.append('disconnect')
    def flush(self):return bytes([self.v%240+1])
def fixture(i,seed):
    n=random.Random(seed).randrange(101,10000)
    if i==8:return dict(_paused=True,_drain_waiter=Box(n),_drain_waiters=[Box(n),Box(n+1)]),()
    if i==12:return dict(_heartbeat_reset_handle=n,_need_heartbeat_reset=True,_heartbeat=3,_loop=Box(n),_closed=True,_req=None,_pong_response_cb=None,_heartbeat_cb=1,_send_heartbeat=1),()
    if i==22:return dict(connected=True,_connection=Box(n)),(None,None,None)
    if i==28:return dict(_ENVELOPE=n,_reconstruction_deadline=n),()
    if i==42:return dict(_epoch=n,_starting_state_dict={'epoch':n}),(n+seed%2,)
    if i in (70,74):return dict(_routes_prefix=str(n),_routes_version=n),()
    if i==93:return dict(_owns_scratch=False,write_file=NS(name=str(n))),()
    if i==130:return dict(_tags_v1={},_tagdata={},_tag_offsets={n:1}),(n,)
    if i==142:return dict(existing_entries={n:'u'},new_entries={},deleted_entries={n}),(n,)
    if i==191:return dict(buffer=io.BytesIO(('é'+str(n)).encode()),encoding='latin-1',errors='strict'),()
    if i==196:return dict(_lock=Box(n),_live=n,_live_stack=[n]),()
    if i==213:return dict(_listener_handle=Box(n),_channel=Box(n)),(None,NS(root_uuid=n))
    if i==219:return dict(_channel=Box(n),_routing_cache={n:'item'}),(None,NS(root_uuid=n))
    if i==237:return dict(middleware=NS(_max_active_size=n,_unscheduled_response_active_size=0,_response_rough_size=2),_unscheduled_rough_size=n+1,_unscheduled_transfers=1),()
    if i==281:return dict(_current_field_size=0,max_part_size=99,messages=[],_field_value=bytearray()),(str(n).encode(),0,2)
    if i==314:return dict(_obj=Box(n),_state=2),()
    if i==316:return dict(_units='bytes',_start=n,_stop=None,_length=None),()
    if i==322:return dict(_headers=[str(n)],_order=[str(n+1)]),(0,)
    if i==342:return dict(headers={},automatically_set_content_length=True,_auto_length=True),(str(n),)
    return {'sentinel':n},{9:(n,[]),10:(),31:([n],),33:('utf-8',{'n':n}),36:(n,),163:(),218:(100,n,None,None,1,n),265:(n,'a','b','c'),277:(n,False)}[i]
def clean(v):
    if isinstance(v,(Box,NS)):return clean(vars(v))
    if isinstance(v,dict):return {k:clean(x) for k,x in v.items()}
    if isinstance(v,(tuple,list)):return tuple(map(clean,v))
    if isinstance(v,io.BytesIO):return v.getvalue()
    return v
def make(x,s):
    i=x['i'];defs={};functions=[];path=x['file']
    for name in [x['fn']]+HELP.get(i,[]):
        node=ast.parse(s[name]).body[0]
        assert not node.decorator_list
        defs[(path,x['cls'],name)]=(ev.tag(ev.dump(node)),node)
        functions.append(node)
    logs=[]
    # No file operations, network connections or actual events from these method bodies.
    env=dict(sys=sys,io=io,os=NS(remove=lambda x:logs.append('remove')),FormMessage=NS(FIELD_DATA='data'),
      send=lambda box,v:box.send(v),GzipDecoderState=NS(SWALLOW_DATA=2),calculate_timeout_when=lambda a,b,c:a+b,
      _decode_capture=lambda data,encoding,errors:data.decode(encoding,errors))
    module=ast.Module([ast.ClassDef(name=x['cls'],bases=[],keywords=[],decorator_list=[],body=functions,type_params=[])],[])
    exec(compile(ast.fix_missing_locations(module),path,'exec',flags=__future__.annotations.compiler_flag),env)
    cls=env[x['cls']]
    if i==42:cls.epoch=property(lambda o:o._epoch)
    return defs,cls,logs
def run(x,obj,seed,mask):
    i=x['i'];_,cls,logs=obj
    initial,args=fixture(i,seed);logs.clear()
    a=object.__new__(cls)
    vars(a).update(copy.deepcopy({k:v for k,v in initial.items() if mask is None or k in mask}))
    val=getattr(a,x['fn'])(*args)
    raw=vars(a)
    if mask is None:final=raw
    else:final={**{k:v for k,v in initial.items() if k not in mask},**{k:v for k,v in raw.items() if k in mask}}
    return clean(val),clean(final),tuple(logs)
def fields(i,z,binding):
    assert z[0]=='emit',z
    a=set(z[1])
    if binding:
        if i==42 and 'epoch' in a:a.remove('epoch');a.add('_epoch')
        if i==31:a={('_regen'+v if v.startswith('__') else v) for v in a}
    return a
def main():
    cases={x['i']:x for x in json.loads(Path(sys.argv[1]).read_text('utf8'))}
    rows=[];records=[]
    assert len({cases[i]['rev'] for i in MASK})==len(MASK)
    for i in MASK:
        x=cases[i];k=x['file'],x['cls'],x['fn']
        a,b=[make(x,z) for z in x['sources']]
        old=ev.cold(a[0]);new=ev.cold(b[0])
        changed={t for t in b[0] if a[0][t][0]!=b[0][t][0]}
        inc,_,_=ev.update('SAF',old,b[0],changed,{k[0]})
        assert new[2]==inc[2]
        specs=[('Stale',fields(i,old[2][k],True)),('Hand',set(MASK[i].split())),('Fresh',fields(i,new[2][k],True)),('Repair',fields(i,inc[2][k],True)),('Unbound',fields(i,new[2][k],False))]
        records.append([i,x['repo'],x['parent'],x['rev'],x['file'],x['cls'],x['fn'],int(k not in changed),len(changed),len(b[0]),*x['sha'],*[' '.join(sorted(m)) for _,m in specs]])
        for seed in range(11201,11221):
            orig=run(x,a,seed,None);expected=run(x,b,seed,None)
            for tag,mask in specs:
                try:status='match' if run(x,b,seed,mask)==expected else 'different'
                except (AttributeError,KeyError):status='trap'
                rows.append([i,seed,x['fn']=='__init__',int(k not in changed),int(orig!=expected),int(orig[0]!=expected[0]),tag,status])
        print(i,len(rows),sum(z[-1]!='match' for z in rows[-100:] if z[-2]=='Repair'))
    for n,header,data in [('transitions','id project parent rev file cls fn unchanged edits nodes parent_file_sha new_file_sha stale hand fresh repair unbound',records),('witness','id seed ctor unchanged changed return_changed arm outcome',rows)]:
        with (D/(n+'.csv')).open('w',newline='') as f:
            w=csv.writer(f);w.writerow(header.split());w.writerows(data)
if __name__=='__main__':main()
