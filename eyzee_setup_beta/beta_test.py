"""Pi test channel and deterministic routing; never bypass signed releases."""
import re

CORE_RELEASE = '0.1.0-beta.16-mg24-lab.13-pi.1'
APP_SLUG = 'eyzee_setup_beta'
MENU_PATH = 'eyzee/ui/living/eyzee-main-menu.yaml'
PRODUCTION_INGRESS = '/config/app/eba672c4_eyzee_setup/ingress'


def require_release(manifest, entitlement):
    if (manifest.get('version') != CORE_RELEASE or entitlement.get('kind') != 'beta' or entitlement.get('plan') != 'core'
            or entitlement.get('active') is not True):
        raise ValueError('This Pi Beta release has not been assigned to this installation yet. Share the installation ID shown below with EyZEE.')


def ingress_from_info(info):
    slug = info.get('slug')
    if not isinstance(slug,str) or not re.fullmatch(r'(?:[0-9a-f]{8}|local)_eyzee_setup_beta',slug):
        raise ValueError('The Beta installer address could not be verified. Reopen EyZEE Setup (Beta) and try again.')
    return '/config/app/'+slug+'/ingress'


def render_ingress(relative, data, ingress):
    if relative.removeprefix('config/') != MENU_PATH or ingress is None:
        return data
    if not isinstance(ingress,str) or not re.fullmatch(r'/config/app/(?:[0-9a-f]{8}|local)_eyzee_setup_beta/ingress',ingress):
        raise ValueError('The saved Beta installer address needs review.')
    if isinstance(data,bytes):
        return data.replace(PRODUCTION_INGRESS.encode(),ingress.encode())
    return data.replace(PRODUCTION_INGRESS,ingress)
