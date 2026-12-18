# 0.1.0-beta.16

- Discover up to eight MG24 dongles and select any of the eight slots.
- Protect each installation’s verified coordinator and other coordinators currently in use.
- Convert supported MG24 gateways to extenders using the tested image, with network-mode preparation and verified completion.
- Verify extender network membership and live Zigbee communication; explicitly transfer an extender between homes.
- Preserve precise coordinator reachability and missing-runtime-identity messages rather than claiming every failed probe is an identity mismatch.
- Label the regular installer EyZEE Setup (Beta), retain its app identity and activation data, and route Updates & Support through its verified Supervisor identity.
- Preserve the approved Beta15 Start Pairing implementation unchanged.

Hardware evidence: fresh HAOS Pi and N150, six MG24 dongles across two Zigbee networks on one LAN, changing DHCP addresses, switch pairing and two-way control, extender transfer and restart recovery. The final consolidated package needs a fresh-install and existing-installation acceptance check before customer-wide publication.
