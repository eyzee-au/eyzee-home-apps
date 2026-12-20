# EyZEE Setup (Beta)

Prepare EyZEE Core or Home on HAOS, using the edition and signed release authorised by the subscription service. Supports aarch64 and amd64. The existing eyzee_setup slug is retained so activation and installer data survive app updates.

1. Install or update EyZEE Setup (Beta), start it and open through a Home Assistant administrator session.
2. Activate a new installation with its own code. Existing activated installations retain their identity.
3. Publish the normal signed Core 0.1.0-beta.16.5 release through the normal subscription admin release form. Eligible active paid and Founding Beta subscribers can use that ordinary release. Previous 16.3 and previously authorised lab assignments remain supported during transition.
4. On a fresh home, choose whether to use eyzee-core.local. Untick this option when another system already uses that hostname.
5. Prepare My Home; keep the page open through the Home Assistant restart. Select the intended, idle coordinator. Eight discovery slots are supported.
6. Existing homes use Updates & Support, Check for Updates and the explicit apply action. Existing rooms, devices, networks and coordinator bindings are preserved.

Beta is shown in the app name, sidebar and setup screen. The Home Assistant catalogue does not provide a Beta stage value, so the app uses the normal catalogue stage with explicit Beta labelling.

The public GitHub app contains no Core payload, installation credentials or signing key. Downloads retain signature, archive, path and payload hash verification.

Groups created in Lighting Groups may be empty when selected during first-light setup. Setup prepares the radio group and confirms the light joining. Room membership alone does not add other lights to a group.

Setup accepts compatible normal Beta16 patch releases from 16.3 onward, retaining the format-1 / requires_setup beta15 / no-migration contract. Signed subscription authorization still supplies the release; incompatible contracts stop before writes.
