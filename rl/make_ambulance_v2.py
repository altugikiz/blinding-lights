"""make_ambulance_v2.py (branch ambulance-final) — one ambulance, fixed depart, one approach,
routable in v2s. Approaches: baha_north/meltem_east (supported), baha_south/meltem_west
(unsupported). Routes validated against sumo/v2s/osm.net.xml.gz (see green-timing audit)."""
ROUTES={
 "baha_north":"336112873#3 336112873#4 91763916#7",     # straight -> req phase 2 (supported)
 "meltem_east":"91763916#3 91763916#5 91763916#7",       # straight -> req phase 0 (supported)
 "baha_south":"91763930#1 91763930#2 91763930#6",       # through -> link 12 protected G phase 2
 "meltem_west":"963338738#0 963338738#3",               # through -> links 16/17 protected G phase 0
}
def generate(approach, depart, out_file):
    edges=ROUTES[approach]
    with open(out_file,"w") as f:
        f.write('<routes>\n  <vType id="ambulance" vClass="emergency" guiShape="emergency" '
                'length="6.5" accel="3.0" decel="6.0" maxSpeed="30" speedFactor="1.0"/>\n')
        f.write(f'  <vehicle id="amb_0_{approach}" type="ambulance" depart="{depart:.1f}" '
                f'departLane="best" departSpeed="max">\n    <route edges="{edges}"/>\n  </vehicle>\n</routes>\n')
    return out_file
