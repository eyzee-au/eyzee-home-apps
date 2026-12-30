# 0.1.2

Recognise signed Core 16.7 lab RC3 for its active Founding Beta installation. Core RC3 automatically confirms lighting group changes, adds manual resync recovery and validates device room assignments. Signature, entitlement, local edit and rollback safeguards unchanged.

# 0.1.1

Use standard numeric Setup versioning because Home Assistant Core on the N150 incorrectly treated the extended beta suffix as not newer. EyZEE Setup remains Beta; the Core RC2 release ID and all compatibility/signature checks are unchanged.

Recognise signed Core 16.7 lab RC2 for an active Founding Beta installation. Signature, entitlement and rollback protections are unchanged. Core RC2 separates Smart Behaviours screens, improves focused/hover form contrast, corrects the Mud Room icon and clarifies room controls.

# 0.1.0-beta.16.7

Recognise the signed 16.7 lab RC1 for an assigned, active Founding Beta installation. Keep normal release compatibility, signature validation and home file protections unchanged.

# 0.1.0-beta.16.5

Fix adding the first light to a group already created in Lighting Groups. Prepare the empty group automatically, let Zigbee2MQTT allocate a free ID, confirm membership, and preserve the prepared group for safe retries. Existing members and other lights in the room are not changed. Previously prepared group setup continues to work.

Accept future compatible normal Beta16 patches without editing an exact-version list. Verify the existing installer contract before fresh-install or update writes. Subscription activation, signed downloads and local-edit protection remain enabled. Core release: 0.1.0-beta.16.5, normal subscription publication.

# 0.1.0-beta.16.4

Add an optional existing Lighting Group selection when setting up a single light, alongside room and name. Confirm the Zigbee group addition before reporting success; retain existing members and reset the optional choice after saving. Group creation stays in Lighting Groups. Preserve pairing and subscription activation. Core release: 0.1.0-beta.16.4, published through the normal subscription release form.

# 0.1.0-beta.16.3

Match dedicated MG24 extenders from Zigbee2MQTT model metadata to Home Assistant devices by MQTT radio IEEE. This handles Home Assistant’s generic Automatically generated definition description. Unknown devices and ordinary Router-type lights/switches stay visible. Preserve the Beta15 predecessor compatibility fix and all pairing functions. Show the configured EyZEE downlight brand/product in EyZEE discovery while retaining original manufacturer/model in source diagnostics and leaving HA/Zigbee2MQTT unchanged. Core acceptance build: 0.1.0-beta.16-lab.rc.3.

# 0.1.0-beta.16.2

Recognise the exact approved Beta15 Start Pairing file when applying the existing Core rc.2 update. Unknown modified files remain blocked. No Core payload, pairing function, home configuration or activation changes.

# 0.1.0-beta.16.1

Exclude the dedicated Dongle-MG24_ZBRouter model from Locate & Set Up Devices. Keep unknown devices and lights/switches that route Zigbee visible. No changes to pairing functions, radio commands or device registry. Core acceptance build: 0.1.0-beta.16-lab.rc.2.

# 0.1.0-beta.16

- Discover up to eight MG24 dongles and select any of the eight slots.
- Protect each installation’s verified coordinator and other coordinators currently in use.
- Convert supported MG24 gateways to extenders using the tested image, with network-mode preparation and verified completion.
- Verify extender network membership and live Zigbee communication; explicitly transfer an extender between homes.
- Preserve precise coordinator reachability and missing-runtime-identity messages rather than claiming every failed probe is an identity mismatch.
- Label the regular installer EyZEE Setup (Beta), retain its app identity and activation data, and route Updates & Support through its verified Supervisor identity.
- Preserve the approved Beta15 Start Pairing implementation unchanged.

Hardware evidence: fresh HAOS Pi and N150, six MG24 dongles across two Zigbee networks on one LAN, changing DHCP addresses, switch pairing and two-way control, extender transfer and restart recovery. The final consolidated package needs a fresh-install and existing-installation acceptance check before customer-wide publication.
