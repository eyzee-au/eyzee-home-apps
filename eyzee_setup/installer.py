"""EyZEE HAOS commissioning. Secrets remain in Supervisor or local app data."""
from __future__ import annotations
import copy, hashlib, io, json, os, secrets, shutil, socket, ssl, struct, threading, time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
import yaml
import edition
import release_policy
from subscription import SubscriptionError, MUTABLE_UI_PATHS
from ruamel.yaml import YAML
from ruamel.yaml.comments import TaggedScalar

VERSION = '0.1.0-beta.16.7.2'
MUTABLE_STATE_PATHS = frozenset({'eyzee/generated_smart_behaviours.yaml','eyzee/templates/fans.yaml'})
Z2M_SLUG = '45df7312_zigbee2mqtt'  # Existing proven MG24 service expects this official repository.
REPOSITORIES = ['https://github.com/zigbee2mqtt/hassio-zigbee2mqtt', 'https://github.com/hassio-addons/repository']
CARD_URL = 'https://raw.githubusercontent.com/thomasloven/lovelace-card-mod/v4.2.0/card-mod.js'
CARD_HASH = 'aff7032826d0f68e83cac5fda3934443f054249a2651ec5b993fc875dd2b10c4'

class SetupError(Exception):
    """A message safe to display to the homeowner."""

class RetryableError(SetupError):
    pass

class Tagged:
    def __init__(self, tag, value): self.tag, self.value = tag, value
class Loader(yaml.SafeLoader): pass
class Dumper(yaml.SafeDumper): pass
def strict_mapping(loader,node,deep=False):
    pairs=loader.construct_pairs(node,deep=deep);out={}
    for key,value in pairs:
        if key in out:raise SetupError('The home configuration contains a duplicate setting. An installer review is required.')
        out[key]=value
    return out
Loader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,strict_mapping)
def load_tag(loader, tag, node):
    if not isinstance(node, yaml.ScalarNode): raise SetupError('This configuration needs an installer review before preparation.')
    return Tagged('!'+tag, loader.construct_scalar(node))
Loader.add_multi_constructor('!', load_tag)
Dumper.add_representer(Tagged, lambda d,v:d.represent_scalar(v.tag,v.value))
def load(text): return yaml.load(text, Loader=Loader) or {}
def dump(data): return yaml.dump(data,Dumper=Dumper,sort_keys=False,allow_unicode=True)
def inc(path,tag='!include'): return Tagged(tag,path)
def merge_document(text, planned):
    """Apply planned additions while retaining comments, quotes and HA tags."""
    rt = YAML(typ='rt')
    rt.preserve_quotes = True
    # HA uses YAML 1.1. In particular, unquoted on/off are booleans.
    rt.version = (1, 1)
    current = rt.load(text)
    desired = rt.load(dump(planned))
    def merge(old, new):
        if (isinstance(old, TaggedScalar) and isinstance(new, TaggedScalar)
                and old.tag == new.tag and old.value == new.value):
            return old
        if isinstance(old, dict) and isinstance(new, dict):
            for key, value in new.items():
                old[key] = merge(old[key], value) if key in old else value
            return old
        if isinstance(old, list) and isinstance(new, list):
            if len(old) > len(new):
                raise SetupError('Existing configuration lists need an installer review.')
            old.extend(new[len(old):])
            return old
        if old == new:
            return old
        return new
    result = merge(current, desired)
    output = io.StringIO()
    rt.dump(result, output)
    rendered = output.getvalue()
    # Compare through HA-compatible parsing, including tagged include values.
    if dump(load(rendered)) != dump(planned):
        raise SetupError('The configuration merge could not be verified. Your settings have been preserved.')
    return rendered
def sha(data): return hashlib.sha256(data).hexdigest()
def atomic(path:Path, data:bytes, mode=0o600):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(path.name+'.eyzee.tmp')
    with tmp.open('wb') as f: f.write(data);f.flush();os.fsync(f.fileno())
    os.chmod(tmp,mode);os.replace(tmp,path)
def inside(base:Path,relative:str):
    p=(base/relative).resolve()
    if p==base.resolve() or base.resolve() not in p.parents: raise SetupError('A configuration path needs an installer review.')
    return p

class API:
    def __init__(self, token=None, base='http://supervisor'):
        self.token=token or os.environ.get('SUPERVISOR_TOKEN',''); self.base=base
    def call(self,path,method='GET',data=None,timeout=60,core=False):
        if not self.token: raise SetupError('Open EyZEE Setup from Home Assistant on HAOS.')
        url=self.base+('/core/api' if core else '')+path
        req=Request(url,data=json.dumps(data).encode() if data is not None else (b'{}' if method=='POST' else None),method=method,
                    headers={'Authorization':'Bearer '+self.token,'Content-Type':'application/json'})
        try:
            with urlopen(req,timeout=timeout) as response: result=json.load(response)
        except (HTTPError,URLError,TimeoutError,OSError,ValueError) as err:
            # Do not surface response bodies: app options may include passwords.
            failure=RetryableError('A setup step could not connect. Try again; if it repeats, share the setup report.')
            failure.diagnostic={'method':method,'path':('/core/api' if core else '')+path,'error_type':type(err).__name__}
            if isinstance(err,HTTPError):failure.diagnostic['http_status']=err.code
            raise failure from err
        if not core:
            if result.get('result')!='ok': raise SetupError('Home Assistant could not complete this setup step. Share the setup report if retrying does not help.')
            return result.get('data',{})
        return result
    def ha(self,path,method='GET',data=None,timeout=60):return self.call(path,method,data,timeout,True)
    def service(self,name,data=None):return self.ha('/services/eyzee_dashboard/'+name,'POST',data or {},timeout=180)
    def ws(self,command):
        """Use HA's supported WebSocket API for discovery flow enumeration."""
        import websocket
        ws=None
        try:
            ws=websocket.create_connection(self.base.replace('http://','ws://').replace('https://','wss://')+'/core/websocket',timeout=15)
            if json.loads(ws.recv()).get('type')!='auth_required':raise ValueError('handshake')
            ws.send(json.dumps({'type':'auth','access_token':self.token}))
            if json.loads(ws.recv()).get('type')!='auth_ok':raise ValueError('authentication')
            ws.send(json.dumps({**command,'id':1}))
            while True:
                result=json.loads(ws.recv())
                if result.get('id')!=1:continue
                if not result.get('success'):raise ValueError('request rejected')
                return result.get('result')
        except Exception as err:
            failure=RetryableError('A setup step could not connect. Try again; if it repeats, share the setup report.')
            failure.diagnostic={'method':'WebSocket','command':command.get('type'),'error_type':type(err).__name__}
            raise failure from err
        finally:
            if ws is not None:ws.close()
    def user_is_admin(self,user_id):
        # Verify the HA ingress identity rather than treat a hidden sidebar as authorization.
        import websocket
        if not user_id:return False
        ws=None
        try:
            ws=websocket.create_connection(self.base.replace('http://','ws://').replace('https://','wss://')+'/core/websocket',timeout=8)
            if json.loads(ws.recv()).get('type')!='auth_required':raise ValueError('handshake')
            ws.send(json.dumps({'type':'auth','access_token':self.token}))
            if json.loads(ws.recv()).get('type')!='auth_ok':raise ValueError('authentication')
            ws.send(json.dumps({'id':1,'type':'config/auth/list'}))
            result=json.loads(ws.recv())
            if not result.get('success'):raise ValueError('identity check unavailable')
            for user in result.get('result',[]):
                if user.get('id')==user_id:return bool(user.get('is_active') and not user.get('system_generated') and (user.get('is_owner') or 'system-admin' in user.get('group_ids',[])))
            return False
        except Exception as err:
            # A restarting Core cannot verify identities. Fail closed for this
            # request, but do not mistake an outage for a non-admin decision.
            raise RetryableError('Home Assistant is reconnecting. Please wait while we check your session again.') from err
        finally:
            if ws is not None:ws.close()


def mqtt_snapshot(service:dict,timeout=12):
    """Read-only MQTT 3.1.1 probe: authenticated connection and retained bridge data."""
    def string(s):
        b=str(s).encode();return struct.pack('!H',len(b))+b
    def packet(first,body):
        n=len(body);length=bytearray()
        while True:
            b=n%128;n//=128;length.append(b|(128 if n else 0))
            if not n:break
        return bytes([first])+length+body
    def read_exact(sock,n):
        b=b''
        while len(b)<n:
            chunk=sock.recv(n-len(b))
            if not chunk:raise SetupError('The home connection closed unexpectedly. Try again.')
            b+=chunk
        return b
    def read_packet(sock):
        first=read_exact(sock,1)[0];size=0;mult=1
        for _ in range(4):
            b=read_exact(sock,1)[0];size+=(b&127)*mult;mult*=128
            if not b&128:break
        else:raise SetupError('The home connection returned an unexpected response.')
        if size>2_000_000:raise SetupError('The home connection returned an oversized response.')
        return first,read_exact(sock,size)
    flags=2;payload=string('eyzee-setup-'+secrets.token_hex(4))
    if service.get('username') is not None:flags|=128;payload+=string(service['username'])
    if service.get('password') is not None:flags|=64;payload+=string(service['password'])
    sock=socket.create_connection((service['host'],int(service.get('port',1883))),timeout=timeout)
    if service.get('ssl'):sock=ssl.create_default_context().wrap_socket(sock,server_hostname=service['host'])
    with sock:
        sock.settimeout(timeout);sock.sendall(packet(0x10,string('MQTT')+bytes([4,flags])+struct.pack('!H',30)+payload))
        first,body=read_packet(sock)
        if first!=0x20 or len(body)!=2 or body[1]!=0:raise SetupError('The home connection could not sign in. Retry preparation.')
        topics=['zigbee2mqtt/bridge/state','zigbee2mqtt/bridge/info','zigbee2mqtt/bridge/converters']
        sock.sendall(packet(0x82,b'\x00\x01'+b''.join(string(t)+b'\x00' for t in topics)))
        result={};end=time.monotonic()+timeout
        while time.monotonic()<end:
            sock.settimeout(max(.1,end-time.monotonic()))
            try:first,body=read_packet(sock)
            except socket.timeout:break
            if first>>4==3:
                n=struct.unpack('!H',body[:2])[0];topic=body[2:2+n].decode();offset=2+n
                if (first>>1)&3:offset+=2
                try: result[topic]=json.loads(body[offset:])
                except ValueError:result[topic]=body[offset:].decode(errors='replace')
                if len(result)==3:break
        sock.sendall(b'\xe0\x00');return result

class Installer:
    def __init__(self,config=Path('/config'),data=Path('/data'),payload=Path('/app/payload'),api=None,sleeper=time.sleep,subscription=None):
        self.config,self.data,self.payload=config,data,payload;self.api=api or API();self.sleep=sleeper
        self.lock=threading.Lock();self.busy=False;self.data.mkdir(parents=True,exist_ok=True)
        self.state=self.read_state();self.state.setdefault('events',[])
        self.subscription=subscription
        self.edition=edition.plan_for(subscription)
        from update_engine import recover
        recover(self)
        if self.existing_installation():
            self.show_existing_installation()
        elif self.state.get('busy') or self.state.get('ready'):
            self.state.update(busy=False,ready=False,phase='interrupted',message='Press Prepare My Home to continue and check your connection safely.')
            self.save()
    def existing_installation(self):
        integration = self.config/'custom_components/eyzee_dashboard/__init__.py'
        if not integration.is_file():
            return False
        # Completed installs remain protected even when a later connection check fails.
        # An untracked integration must never be adopted by the fresh installer.
        return bool(self.state.get('installation_complete') or self.state.get('ready')
                    or not self.state.get('files'))

    def show_existing_installation(self):
        self.state.update(installation_complete=True, ready=False, phase='installed',
                          message='EyZEE Core is already installed. Open EyZEE Core to continue.')
        self.state['busy'] = self.busy
        self.save()

    def read_state(self):
        p=self.data/'progress.json'
        return json.loads(p.read_text()) if p.exists() else {'phase':'idle','message':'Ready to prepare your home.','owned_apps':[],'files':{},'events':[]}
    def save(self):atomic(self.data/'progress.json',json.dumps(self.state,indent=2).encode())
    def status(self):
        with self.lock:
            result = {k:copy.deepcopy(v) for k,v in self.state.items() if k in {'phase','message','busy','events','gateways','release','backup','ready','support_code','checks','app_versions','diagnostic','home_hostname','use_core_address'}}
            result['installed'] = self.existing_installation()
            result['can_check_connection'] = bool(self.state.get('vscode_slug'))
            if self.subscription is not None:
                result['subscription']=self.subscription.summary()
                result['installed_release']=self.state.get('installed_release')
                result['available_release']=self.subscription.state.get('available_release')
            return result
    def stage(self,phase,message):
        with self.lock:
            self.state.update(phase=phase,message=message,release=VERSION)
            self.state['events']=(self.state.get('events',[])+[{'stage':phase,'message':message,'time':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())}])[-50:];self.save()
    def start(self,task,*args):
        with self.lock:
            if self.busy:raise SetupError('Preparation is already running.')
            if self.existing_installation():self.state['installation_complete']=True
            self.busy=True;self.state['busy']=True;self.state['ready']=False;self.state.pop('diagnostic',None);self.save()
        def run():
            try:task(*args)
            except Exception as err:
                failed=self.state.get('phase','unknown')
                self.stage('failed',str(err) if isinstance(err,(SetupError,SubscriptionError)) else 'Preparation stopped safely. Please share the setup report with support.')
                with self.lock:
                    self.state['support_code']=failed
                    if getattr(err,'diagnostic',None):self.state['diagnostic']=err.diagnostic
                    self.save()
            finally:
                with self.lock:self.busy=False;self.state['busy']=False;self.save()
        threading.Thread(target=run,daemon=True).start()
    def wait(self,fn,timeout=180):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            try:
                v=fn()
                if v:return v
            except RetryableError:pass
            self.sleep(3)
        raise SetupError('This step took longer than expected. Check power and network, then try again.')
    def write_owned(self,relative,content,replace=False,verified_hash=None):
        dest=inside(self.config,relative);b=content.encode() if isinstance(content,str) else content
        if dest.exists():
            old=dest.read_bytes()
            if old==b:return
            old_hash=sha(old)
            if not replace or (self.state['files'].get(relative)!=old_hash and verified_hash!=old_hash):
                raise SetupError('Existing home files need an installer review. Your current files have been preserved.')
            backup=inside(self.data/'file-backups',relative);backup.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(dest,backup)
        atomic(dest,b,0o600 if relative.endswith('configuration.yaml') else 0o644)
        self.state['files'][relative]=sha(b);self.save()
    def payload_text(self,relative):
        """Read a payload text file rendered for the activated edition."""
        return self.render_release(relative,(self.payload/relative).read_text(encoding='utf-8'),self.edition)
    def check_release_compatibility(self,manifest,release=None):
        try:
            release_policy.require_release(manifest,self.subscription.state.get('entitlement',{}))
            if release is not None:
                release_policy.require_package(release)
        except ValueError as error:
            raise SetupError(str(error)) from None
    def prepare_setup_ingress(self):
        try:
            ingress=release_policy.ingress_from_info(self.api.call('/addons/self/info'))
        except ValueError as error:
            raise SetupError(str(error)) from None
        self.state['setup_ingress']=ingress;self.save()
    def render_release(self,relative,data,plan):
        try:
            return release_policy.render_ingress(relative,edition.render(data,plan),self.state.get('setup_ingress'))
        except ValueError as error:
            raise SetupError(str(error)) from None
    def write_payload(self,relative,data):
        """Write one config payload file using the edition rendering rules."""
        # Generated homeowner state is never overwritten. On a fresh
        # installation only, rooms.yaml gets its default project name rendered
        # for the edition. An existing customer-edited rooms.yaml is preserved
        # byte-for-byte and is excluded from managed updates.
        generated_state=relative.startswith('eyzee/state/') or relative in MUTABLE_STATE_PATHS
        preserve=generated_state or relative in MUTABLE_UI_PATHS
        if preserve and (self.config/relative).exists():return
        if relative=='eyzee/state/rooms.yaml' or not generated_state:
            data=self.render_release(relative,data,self.edition)
        self.write_owned(relative,data,replace=True)
    def config_plan(self):
        self.pending_packages={};self.theme_target=None
        p=self.config/'configuration.yaml'
        text=p.read_text() if p.exists() else 'default_config:\n'
        c=load(text)
        if not isinstance(c,dict):raise SetupError('The existing home configuration needs an installer review.')
        existing='eyzee_dashboard' in c
        for key in ('homeassistant','frontend','lovelace'):
            if key in c and c[key] is not None and not isinstance(c[key],dict):
                raise SetupError('Your existing home uses a configuration layout that needs an installer review.')
        if not existing:
            ha=c.setdefault('homeassistant',{}) or {};c['homeassistant']=ha
            packages=ha.setdefault('packages',{})
            entries={'eyzee_setup_core':inc('eyzee/installation/core.yaml'),'eyzee_smart_behaviours':inc('eyzee/generated_smart_behaviours.yaml')}
            if isinstance(packages,dict):
                for key,value in entries.items():
                    if key in packages:
                        current=packages[key]
                        if not isinstance(current,Tagged) or current.tag!=value.tag or current.value!=value.value:
                            raise SetupError('EyZEE configuration already exists and needs an installer review.')
                    packages[key]=value
            elif isinstance(packages,Tagged) and packages.tag=='!include_dir_named':
                directory=inside(self.config,packages.value)
                for key,value in entries.items():
                    target=directory/(key+'.yaml')
                    if target.exists() and target.relative_to(self.config).as_posix() not in self.state['files']:raise SetupError('EyZEE configuration already exists and needs an installer review.')
                    self.pending_packages=getattr(self,'pending_packages',{})
                    self.pending_packages[target.relative_to(self.config).as_posix()]=dump(self.core_package()) if key=='eyzee_setup_core' else '!include /config/eyzee/generated_smart_behaviours.yaml\n'
            else:raise SetupError('Your package configuration needs an installer review before adding EyZEE.')
        # Keep the active theme directory available for the owner's other themes.
        frontend=c.setdefault('frontend',{}) or {};c['frontend']=frontend
        themes=frontend.get('themes')
        if themes is None:
            frontend['themes']=inc('themes','!include_dir_merge_named')
            self.theme_target='themes/eyzee_home.yaml'
        elif isinstance(themes,dict):
            theme=edition.product_name(self.edition)
            themes.setdefault(theme,yaml.safe_load(self.payload_text('config/eyzee/themes/eyzee_home.yaml'))[theme])
        elif isinstance(themes,Tagged) and themes.tag=='!include_dir_merge_named':
            dest=inside(self.config,themes.value)/'eyzee_home.yaml'
            self.theme_target=dest.relative_to(self.config).as_posix()
        else:raise SetupError('Your theme configuration needs an installer review.')
        modules=frontend.setdefault('extra_module_url',[])
        if not isinstance(modules,list):raise SetupError('Your dashboard resources need an installer review.')
        if '/local/eyzee/card-mod.js' not in modules:modules.append('/local/eyzee/card-mod.js')
        lovelace=c.setdefault('lovelace',{}) or {};c['lovelace']=lovelace
        dashboards=lovelace.setdefault('dashboards',{})
        supplied=yaml.safe_load(self.payload_text('config/eyzee/dashboards.yaml'))
        if isinstance(dashboards,dict):
            for key,value in supplied.items():
                if key in dashboards and dashboards[key]!=value:raise SetupError('An existing dashboard needs an installer review.')
                dashboards[key]=value
        elif isinstance(dashboards,Tagged) and dashboards.tag=='!include' and dashboards.value=='eyzee/dashboards.yaml':pass
        else:raise SetupError('Your dashboard configuration needs an installer review.')
        # Add custom quirks without redirecting an existing quirk path.
        zha=c.get('zha')
        if zha is None:c['zha']={'enable_quirks':True,'custom_quirks_path':'/config/custom_zha_quirks'}
        elif isinstance(zha,dict):
            if zha.get('enable_quirks') is False:
                raise SetupError('Custom device support is disabled in your home. Your setting has been preserved for installer review.')
            custom=zha.get('custom_quirks_path','/config/custom_zha_quirks')
            if custom!='/config/custom_zha_quirks':raise SetupError('Your existing device-support directory needs an installer review.')
            zha['enable_quirks']=True;zha['custom_quirks_path']=custom
        else:raise SetupError('Your device-support configuration needs an installer review.')
        return text,merge_document(text,c)
    def core_package(self):
        d={domain:inc('/config/eyzee/helpers/'+filename+'.yaml') for domain,filename in [('input_number','input_numbers'),('input_boolean','input_booleans'),('input_select','input_selects'),('input_text','input_texts'),('input_datetime','input_datetimes')]}
        d.update(eyzee_dashboard={},script=inc('/config/eyzee/scripts','!include_dir_merge_named'));return d
    def inventory(self):return self.api.call('/addons').get('addons',[])
    def app_info(self,slug):return self.api.call('/addons/'+slug+'/info')
    def ensure_app(self,slug):
        installed={a['slug'] for a in self.inventory()}
        if slug not in installed:
            if slug not in self.state['owned_apps']:self.state['owned_apps'].append(slug);self.save()
            self.api.call('/store/addons/'+slug+'/install','POST',{},timeout=900)
        if slug in self.state['owned_apps']:
            self.api.call('/addons/'+slug+'/options','POST',{'boot':'auto','auto_update':False})
        info=self.app_info(slug)
        self.state.setdefault('app_versions',{})[slug]=info.get('version','unknown');self.save()
        return info
    def options(self,slug,changes):
        current=self.app_info(slug)['options'];current.update(changes)
        result=self.api.call('/addons/'+slug+'/options/validate','POST',current)
        if not result.get('valid',False):raise SetupError('An app requires updated setup settings. Please share the setup report.')
        self.api.call('/addons/'+slug+'/options','POST',{'options':current,'boot':'auto','auto_update':False})
    def start_app(self,slug):
        if self.app_info(slug).get('state')!='started':self.api.call('/addons/'+slug+'/start','POST',{},timeout=180)
        self.wait(lambda:self.app_info(slug).get('state')=='started')
    def mqtt_entries(self):return [e for e in self.api.ha('/config/config_entries/entry') if e.get('domain')=='mqtt' and e.get('source')!='ignore']
    def connect_mqtt(self,service):
        entries=self.mqtt_entries()
        if entries:
            if any(e.get('state')=='loaded' for e in entries):return
            raise SetupError('Your existing home connection is offline. Restore that connection before preparing EyZEE.')
        flows=self.api.ws({'type':'config_entries/flow/progress'})
        discovered=next((f for f in flows if f.get('handler')=='mqtt' and f.get('context',{}).get('source')=='hassio'),None)
        if discovered:
            flow=self.api.ha('/config/config_entries/flow/'+discovered['flow_id'])
            if flow.get('step_id')=='hassio_confirm':flow=self.api.ha('/config/config_entries/flow/'+flow['flow_id'],'POST',{})
        else:
            flow=self.api.ha('/config/config_entries/flow','POST',{'handler':'mqtt'})
            if flow.get('type')=='menu' and 'broker' in flow.get('menu_options',[]):
                flow=self.api.ha('/config/config_entries/flow/'+flow['flow_id'],'POST',{'next_step_id':'broker'})
            if flow.get('step_id')=='broker':
                flow=self.api.ha('/config/config_entries/flow/'+flow['flow_id'],'POST',{'broker':service['host'],'port':int(service['port']),'username':service.get('username',''),'password':service.get('password','')})
        if flow.get('type')!='create_entry' and not self.mqtt_entries():raise SetupError('The home connection needs a setup update. Share the report; no manual technical settings are required.')
        self.wait(lambda:any(e.get('state')=='loaded' for e in self.mqtt_entries()),90)
    def prepare(self, use_core_address=False):
        if self.existing_installation():
            self.show_existing_installation()
            return
        if self.subscription is not None:
            # No HA configuration/app mutations occur before authorisation and
            # signature verification. The public Setup container has no payload.
            self.stage('checking_access','Checking your EyZEE updates and support access.')
            manifest=self.subscription.release()
            self.check_release_compatibility(manifest)
            self.prepare_setup_ingress()
            # release() refreshes the signed entitlement before any file work.
            self.edition=edition.plan_for(self.subscription)
            stage,release=self.subscription.download(manifest)
            try:
                self.check_release_compatibility(manifest,release)
            except SetupError:
                shutil.rmtree(stage)
                raise
            self.payload=stage/'payload'
            self.state['installed_release']=manifest['version']
            self.state['expected_converters']=[p.name for p in (self.payload/'device-support/zigbee2mqtt/external_converters').glob('*') if p.is_file()]
            self.save()
        self.state["use_core_address"] = use_core_address
        self.save()
        self.stage('checking','Checking your home.')
        self.api.call('/supervisor/info');self.api.call('/os/info');self.api.ha('/config');self.verify_payload()
        if shutil.disk_usage(self.config).free<3*1024**3:raise SetupError('Your system needs at least 3 GB of free storage before preparation.')
        config_path=self.config/'configuration.yaml'
        original_bytes=config_path.read_bytes() if config_path.exists() else None
        original,planned=self.config_plan()  # Refuse incompatible layouts before app or file writes.
        # Check shared device-support filenames before any backup/app mutation.
        support = [(src, src.relative_to(self.payload/'config').as_posix())
                   for src in (self.payload/'config/custom_zha_quirks').rglob('*') if src.is_file()]
        support += [(src, 'zigbee2mqtt/external_converters/'+src.name)
                    for src in (self.payload/'device-support/zigbee2mqtt/external_converters').glob('*') if src.is_file()]
        for src, relative in support:
            dest = inside(self.config, relative)
            if (dest.exists() and dest.read_bytes() != src.read_bytes()
                    and self.state['files'].get(relative) != sha(dest.read_bytes())):
                raise SetupError('An existing device-support file conflicts with EyZEE: '+relative+'. Your files have been preserved.')
        # Unknown prior EyZEE code is preserved. This is an installer, not an unreviewed upgrade.
        for src in (self.payload/'config/custom_components/eyzee_dashboard').glob('*'):
            if not src.is_file():continue
            dest=self.config/'custom_components/eyzee_dashboard'/src.name
            if dest.exists() and dest.read_bytes()!=src.read_bytes() and self.state['files'].get(dest.relative_to(self.config).as_posix())!=sha(dest.read_bytes()):
                raise SetupError('An earlier EyZEE version is installed. Please use a fresh test system or ask your installer to review the update.')
        zpath=self.config/'zigbee2mqtt/configuration.yaml'
        zdata=yaml.safe_load(zpath.read_text()) or {} if zpath.exists() else {}
        configured=bool((zdata.get('serial') or {}).get('port'))
        self.state['existing_network']=configured;self.save()
        self.stage('backup','Saving a recovery copy of your home.')
        if not self.state.get('backup'):
            backup=self.api.call('/backups/new/full','POST',{'name':'Before EyZEE Setup '+VERSION},timeout=1200)
            if not backup.get('slug'):raise SetupError('The recovery copy could not be confirmed. Preparation has stopped.')
            self.state['backup']=backup['slug'];self.save()
        self.stage('apps','Preparing the supporting apps. This can take several minutes.')
        existing={a['slug'] for a in self.inventory()}
        # Preserve an external MQTT integration; automated gateway setup here requires the HAOS broker.
        if self.mqtt_entries() and 'core_mosquitto' not in existing:
            raise SetupError('Your existing home uses another connection service. An installer should review it before adding EyZEE.')
        for url in REPOSITORIES:
            repos=self.api.call('/store/repositories')
            repos=repos.get('repositories',[]) if isinstance(repos,dict) else repos
            if not any(r.get('source')==url or r.get('url')==url for r in repos):self.api.call('/store/repositories','POST',{'repository':url})
        self.api.call('/store/reload','POST',{},timeout=180)
        store=self.api.call('/store/addons')
        apps=store.get('addons',[]) if isinstance(store,dict) else store
        vscode=next((a['slug'] for a in apps if a.get('name')=='Studio Code Server'),None)
        if not vscode:raise SetupError('The support app download is unavailable. Check internet access and retry.')
        self.state['vscode_slug']=vscode;self.save()
        for slug in ['core_mosquitto','core_ssh',Z2M_SLUG,vscode]:self.ensure_app(slug)
        if 'core_ssh' in self.state['owned_apps']:
            credentials=self.data/'support-credentials.json'
            creds=json.loads(credentials.read_text()) if credentials.exists() else {'terminal_password':secrets.token_urlsafe(32)}
            atomic(credentials,json.dumps(creds).encode())
            self.options('core_ssh',{'password':creds['terminal_password']})
            # Keep network SSH closed; support is available through authenticated HA ingress.
            self.api.call('/addons/core_ssh/options','POST',{'network':{'22/tcp':None}})
        self.start_app('core_mosquitto');self.start_app('core_ssh');self.start_app(vscode)
        self.stage('connection','Connecting the home services.')
        service=self.wait(lambda:self.api.call('/services/mqtt'),90)
        mqtt_snapshot(service,3)
        self.connect_mqtt(service)
        if not configured:
            # Do not overwrite any configured network, even if the app is stopped.
            if zpath.exists() and (zdata.get('serial') or {}).get('port'):raise SetupError('A Zigbee network already exists. Its settings have been preserved.')
            # Let the installed Zigbee2MQTT version generate its own schema/defaults.
            if not zpath.exists():
                self.options(Z2M_SLUG,{'data_path':'/config/zigbee2mqtt','force_onboarding':True})
                self.start_app(Z2M_SLUG)
                self.wait(lambda:zpath.exists(),90)
                self.api.call('/addons/'+Z2M_SLUG+'/stop','POST',{},timeout=180)
                self.wait(lambda:self.app_info(Z2M_SLUG).get('state')!='started',60)
                zdata=yaml.safe_load(zpath.read_text()) or {}
            zdata['onboarding']=False
            zdata.setdefault('homeassistant',{})['enabled']=True
            if not zdata.get('mqtt',{}).get('server'):
                zdata['mqtt']={'base_topic':'zigbee2mqtt','server':'mqtt://'+service['host']+':'+str(service['port']),'user':service.get('username'),'password':service.get('password')}
            if zdata.get('mqtt',{}).get('base_topic','zigbee2mqtt')!='zigbee2mqtt':
                raise SetupError('Your existing Zigbee connection uses custom settings. An installer review is required.')
            zdata.setdefault('serial',{})
            # Required by current Z2M versions for the user's trusted converters.
            zdata.setdefault('advanced',{})['enable_external_js']=True
            if zpath.exists():
                atomic(self.data/'zigbee2mqtt-before.yaml',zpath.read_bytes())
                self.state['files']['zigbee2mqtt/configuration.yaml']=sha(zpath.read_bytes());self.save()
            self.write_owned('zigbee2mqtt/configuration.yaml',yaml.safe_dump(zdata,sort_keys=False),replace=True)
            self.options(Z2M_SLUG,{'data_path':'/config/zigbee2mqtt','force_onboarding':False,'mqtt':{},'serial':{}})
        elif self.app_info(Z2M_SLUG).get('options',{}).get('data_path')!='/config/zigbee2mqtt':
            raise SetupError('Your existing Zigbee files use another location. Their settings have been preserved for installer review.')
        if configured:
            if zdata.get('mqtt',{}).get('base_topic','zigbee2mqtt')!='zigbee2mqtt':raise SetupError('Your existing Zigbee connection uses custom settings. An installer review is required.')
            if not zdata.get('advanced',{}).get('enable_external_js',False):
                atomic(self.data/'zigbee2mqtt-before.yaml',zpath.read_bytes())
                self.state['files']['zigbee2mqtt/configuration.yaml']=sha(zpath.read_bytes());self.save()
                zdata.setdefault('advanced',{})['enable_external_js']=True
                self.write_owned('zigbee2mqtt/configuration.yaml',yaml.safe_dump(zdata,sort_keys=False),replace=True)
                self.state['z2m_restart_needed']=True;self.save()
        self.stage('files','Preparing EyZEE Core and device support.')
        self.verify_payload()
        for src in sorted((self.payload/'config').rglob('*')):
            if not src.is_file():continue
            rel=src.relative_to(self.payload/'config').as_posix()
            self.write_payload(rel,src.read_bytes())
        theme_source = 'eyzee/themes/eyzee_home.yaml'
        if self.theme_target and self.theme_target != theme_source:
            theme_reference = Path(os.path.relpath(
                self.config / theme_source,
                (self.config / self.theme_target).parent,
            )).as_posix()
            self.write_owned(self.theme_target, dump(inc(theme_reference)), replace=True)
        for src in (self.payload/'device-support/zigbee2mqtt/external_converters').glob('*'):
            self.write_owned('zigbee2mqtt/external_converters/'+src.name,src.read_bytes(),replace=True)
        with urlopen(CARD_URL,timeout=45) as response:card=response.read(1_000_001)
        if sha(card)!=CARD_HASH:raise SetupError('A dashboard download could not be verified. Preparation has stopped.')
        self.write_owned('www/eyzee/card-mod.js',card,replace=True)
        self.write_owned('eyzee/installation/core.yaml',dump(self.core_package()))
        for rel,content in getattr(self,'pending_packages',{}).items():self.write_owned(rel,content)
        # configuration.yaml has its own recovery copy; installation data never gets reset.
        config_path=self.config/'configuration.yaml'
        original_content=original_bytes if original_bytes is not None else original.encode()
        if config_path.exists() and config_path.read_bytes()!=original_content:
            raise SetupError('Your home configuration changed during preparation. It has been preserved; retry preparation.')
        atomic(self.data/'configuration-before.yaml',original_content)
        atomic(config_path,planned.encode())
        self.stage('checking_configuration','Checking EyZEE Core before restarting.')
        try:self.api.call('/core/check','POST',{},timeout=180)
        except Exception:
            atomic(config_path,original_content);raise SetupError('The home configuration check failed. Your previous configuration has been restored. Share the setup report.')
        self.stage('restarting','Starting EyZEE Core. Please keep this screen open.')
        try:self.api.call('/core/restart','POST',{},timeout=180)
        except RetryableError:pass  # Core may close its connection once restart is accepted.
        self.wait(lambda:self.has_service('setup_zigbee_coordinator'),240)
        self.api.service('refresh_device_inventory');self.api.service('build_room_views')
        self.api.service('discover_eyzee_devices')
        if configured:
            self.start_app(Z2M_SLUG)
            if self.state.get('z2m_restart_needed'):
                self.api.call('/addons/'+Z2M_SLUG+'/restart','POST',{},timeout=180)
                self.wait(lambda:self.app_info(Z2M_SLUG).get('state')=='started',120)
                self.state['z2m_restart_needed']=False;self.save()
            self.verify_ready()
        else:self.discover()
    def use_home_hostname(self):
        """Apply the owner-selected Core hostname only after readiness."""
        try:
            current = self.api.call('/host/info').get('hostname')
            if not current:
                raise SetupError('The current home address could not be checked.')
            self.state.setdefault('previous_hostname', current)
            self.save()
            if current != 'eyzee-core':
                self.api.call('/host/options', 'POST', {'hostname': 'eyzee-core'})
            # Read back instead of claiming that a successful POST proves the change.
            if self.api.call('/host/info').get('hostname') != 'eyzee-core':
                raise SetupError('The new home address could not be confirmed yet.')
            self.state['home_hostname'] = 'eyzee-core'
            self.stage('ready', 'Your home is ready. The eyzee-core.local address is set; it may take a moment to become available.')
        except Exception:
            self.state.pop('home_hostname', None)
            self.stage('ready', 'Your home is ready, but the new address could not be confirmed. Keep using your current address and review the hostname in Home Assistant network settings.')
        finally:
            self.state['ready'] = True
            self.save()

    def verify_payload(self):
        manifest=json.loads((self.payload.parent/'payload-hashes.json').read_text())
        for rel,expected in manifest.items():
            p=inside(self.payload,rel)
            if not p.is_file() or sha(p.read_bytes())!=expected:raise SetupError('The EyZEE download could not be verified. Please reinstall the Setup app.')
    def activate_subscription(self,code):
        if self.subscription is None:raise SubscriptionError('Official downloads are not configured.')
        self.subscription.activate(code)
        self.stage('installed' if self.existing_installation() else 'idle','Your EyZEE installation is activated.')
    def check_updates(self):
        if self.subscription is None:raise SubscriptionError('Official downloads are not configured.')
        self.subscription.check()
        manifest=self.subscription.release()
        self.check_release_compatibility(manifest)
        current=self.state.get('installed_release')
        self.stage('installed' if self.existing_installation() else 'idle',
                   'Your authorised EyZEE release is already installed.' if current==manifest['version'] else
                   'EyZEE release '+manifest['version']+' is available for this installation.')
    def apply_update(self):
        from update_engine import apply
        apply(self)
    def has_service(self,name):
        return any(s.get('domain')=='eyzee_dashboard' and name in s.get('services',{}) for s in self.api.ha('/services'))
    def gateway_scan(self):
        request_id=secrets.token_hex(16)
        self.api.service('identify_mg24',{'request_id':request_id})
        def complete():
            state=self.api.ha('/states/sensor.eyzee_zigbee_coordinator_discovery')
            attrs=state.get('attributes',{})
            if attrs.get('request_id')!=request_id or state.get('state')=='working':return False
            if state.get('state')=='failed':raise SetupError('Gateway discovery did not finish. Check the network and try Find Again.')
            return True
        self.wait(complete,180)
    def discover(self):
        self.stage('finding_gateway','Looking for your Zigbee gateway. Check its power and Ethernet cable.')
        self.gateway_scan()
        gateways=[]
        for slot in range(1,9):
            state=self.api.ha('/states/sensor.eyzee_zigbee_gateway_'+str(slot));a=state.get('attributes',{})
            if a.get('can_setup'):
                gateways.append({'slot':slot,'mac':a.get('mac_address'),'address':a.get('ip_address'),'name':'EyZEE Zigbee Gateway'})
        with self.lock:self.state['gateways']=gateways;self.save()
        self.stage('choose_gateway','Choose your Zigbee gateway.' if gateways else 'We could not find a ready gateway. Check its power and Ethernet cable, then press Find Again.')
    def connect_gateway(self,slot,mac):
        if not self.state.get('gateways'):raise SetupError('Find your gateway before connecting.')
        candidate=next((g for g in self.state['gateways'] if g['slot']==slot and g['mac']==mac),None)
        if not candidate:raise SetupError('The gateway list changed. Find your gateway again.')
        self.stage('connecting_gateway','Connecting your Zigbee gateway.')
        # Re-discover and pin the user's selection to MAC, not a stale slot.
        self.gateway_scan();found=None
        for index in range(1,9):
            a=self.api.ha('/states/sensor.eyzee_zigbee_gateway_'+str(index)).get('attributes',{})
            if a.get('mac_address')==mac and a.get('can_setup'):found=index;break
        if not found:raise SetupError('The selected gateway is no longer ready. Check its connection and find it again.')
        self.api.service('prepare_zigbee_coordinator',{'slot':found})
        preflight=self.api.ha('/states/sensor.eyzee_zigbee_coordinator_setup')
        if not preflight.get('attributes',{}).get('ready'):raise SetupError('The gateway cannot be set up safely. Your existing network has been preserved.')
        self.api.service('setup_zigbee_coordinator',{'slot':found})
        def connected():
            s=self.api.ha('/states/sensor.eyzee_zigbee_coordinator_setup')
            if s['state'] in ('failed','blocked'):raise SetupError('The gateway could not be verified. Check its status before retrying setup.')
            return s.get('attributes',{}).get('ready') and s['state']=='ready'
        self.wait(connected,240);self.verify_ready()
    def verify_ready(self):
        self.stage('verifying','Checking that your home is ready.')
        if not any(e.get('state')=='loaded' for e in self.mqtt_entries()):raise SetupError('The home connection is not ready yet. Retry preparation.')
        service=self.api.call('/services/mqtt')
        def online_snapshot():
            snapshot=mqtt_snapshot(service,5);bridge=snapshot.get('zigbee2mqtt/bridge/state',{})
            online=bridge.get('state')=='online' if isinstance(bridge,dict) else bridge=='online'
            return snapshot if online and snapshot.get('zigbee2mqtt/bridge/info') and 'zigbee2mqtt/bridge/converters' in snapshot else None
        snapshot=self.wait(online_snapshot,90)
        bridge=snapshot.get('zigbee2mqtt/bridge/state',{})
        online=bridge.get('state')=='online' if isinstance(bridge,dict) else bridge=='online'
        serial=(snapshot.get('zigbee2mqtt/bridge/info',{}).get('config',{}).get('serial',{}) or {}).get('port')
        configured=(yaml.safe_load((self.config/'zigbee2mqtt/configuration.yaml').read_text()).get('serial',{}) or {}).get('port')
        if not online or not serial or serial!=configured:raise SetupError('The Zigbee gateway is not connected yet. Check its power and network, then retry.')
        converters=snapshot.get('zigbee2mqtt/bridge/converters',[])
        loaded={c.get('name') for c in converters if isinstance(c,dict)} if isinstance(converters,list) else set()
        expected=set(self.state['expected_converters']) if 'expected_converters' in self.state else {p.name for p in (self.payload/'device-support/zigbee2mqtt/external_converters').glob('*') if p.is_file()}
        if not expected<=loaded:raise SetupError('Some device support files did not load. Share the setup report so we can match them to this Zigbee version.')
        for slug in ['core_mosquitto','core_ssh',Z2M_SLUG,self.state['vscode_slug']]:
            if self.app_info(slug).get('state')!='started':raise SetupError('A supporting app has stopped. Please retry preparation.')
        for service_name in ['setup_zigbee_coordinator','build_room_views','refresh_device_inventory']:
            if not self.has_service(service_name):raise SetupError('EyZEE Core did not finish starting. Retry preparation.')
        with self.lock:self.state.update(installation_complete=True,ready=True,checks={'home':True,'connection':True,'gateway':True,'device_support':True,'support_apps':True});self.save()
        self.stage('ready','Your home is ready. Open EyZEE Core to add your rooms and devices.')
        if self.state.get('use_core_address') and self.state.get('home_hostname') != 'eyzee-core':
            self.use_home_hostname()
