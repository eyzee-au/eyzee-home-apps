"""Signed release compatibility and deterministic routing; never bypass signed releases."""
import re

CORE_RELEASE = '0.1.0-beta.16.5'
ACCEPTANCE_RELEASE = '0.1.0-beta.16-lab.rc.3'
PI_ACCEPTANCE_RELEASE = '0.1.0-beta.16-lab.rc.3-pi.1'
APP_SLUG = 'eyzee_setup'
MENU_PATH = 'eyzee/ui/living/eyzee-main-menu.yaml'
PRODUCTION_INGRESS = '/config/app/eba672c4_eyzee_setup/ingress'


def require_release(manifest, entitlement):
    # Signature and entitlement were verified by SubscriptionClient.release().
    # Compatible normal Beta16 patches do not need a new Setup allow-list entry.
    version = manifest.get('version')
    normal = re.fullmatch(r'0\.1\.0-beta\.16\.([1-9][0-9]*)', version or '')
    if normal and int(normal[1]) >= 3:
        return
    # The subscription service limits this signed trial to the assigned installation.
    if version in ('0.1.0-beta.16.7-lab.rc.1', '0.1.0-beta.16.7-lab.rc.2', '0.1.0-beta.16.7-lab.rc.3') and entitlement.get("active") is True and entitlement.get("kind") == "beta":
        return
    if version not in (ACCEPTANCE_RELEASE, PI_ACCEPTANCE_RELEASE, '0.1.0-beta.16-lab.rc.1', '0.1.0-beta.16-lab.rc.2'):
        raise ValueError('This EyZEE release needs a compatible Setup version. Please update EyZEE Setup and check again.')


def require_package(release):
    """Accept only the existing archive format and migration-free installer contract."""
    if (type(release.get('format')) is not int or release['format'] != 1
            or release.get('requires_setup') != '0.1.0-beta.15'
            or release.get('migration') != 'none'):
        raise ValueError('This EyZEE release needs a newer installer or a migration review.')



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
