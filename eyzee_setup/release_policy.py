"""Signed release compatibility and deterministic routing; never bypass signed releases."""
import re

CORE_RELEASE = '0.1.0-beta.16.4'
ACCEPTANCE_RELEASE = '0.1.0-beta.16-lab.rc.3'
PI_ACCEPTANCE_RELEASE = '0.1.0-beta.16-lab.rc.3-pi.1'
APP_SLUG = 'eyzee_setup'
MENU_PATH = 'eyzee/ui/living/eyzee-main-menu.yaml'
PRODUCTION_INGRESS = '/config/app/eba672c4_eyzee_setup/ingress'


def require_release(manifest, entitlement):
    if manifest.get('version') not in (CORE_RELEASE, '0.1.0-beta.16.3', ACCEPTANCE_RELEASE, PI_ACCEPTANCE_RELEASE, '0.1.0-beta.16-lab.rc.1', '0.1.0-beta.16-lab.rc.2'):
        raise ValueError('The matching EyZEE Beta release is not available for this installation yet. Check for updates after EyZEE publishes it.')



def ingress_from_info(info):
    slug = info.get('slug')
    if not isinstance(slug,str) or not re.fullmatch(r'(?:[0-9a-f]{8}|local)_eyzee_setup',slug):
        raise ValueError('The EyZEE installer address could not be verified. Reopen EyZEE Setup (Beta) and try again.')
    return '/config/app/'+slug+'/ingress'


def render_ingress(relative, data, ingress):
    if relative.removeprefix('config/') != MENU_PATH or ingress is None:
        return data
    if not isinstance(ingress,str) or not re.fullmatch(r'/config/app/(?:[0-9a-f]{8}|local)_eyzee_setup/ingress',ingress):
        raise ValueError('The saved EyZEE installer address needs review.')
    if isinstance(data,bytes):
        return data.replace(PRODUCTION_INGRESS.encode(),ingress.encode())
    return data.replace(PRODUCTION_INGRESS,ingress)
