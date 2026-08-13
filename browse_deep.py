"""Deep browse of AsGlobalPV to find all actual variables."""
from asyncua.sync import Client

PLC = "opc.tcp://192.168.150.2:4840"

def browse_all(node, depth=0, max_depth=6):
    if depth > max_depth:
        return
    try:
        children = node.get_children()
    except:
        return
    for child in children:
        try:
            name = child.read_browse_name()
            node_id = child.nodeid.to_string()
            nc = child.read_node_class()
            line = f"{'  '*depth}{name.Name}  [{node_id}]"

            if nc.value == 2:  # Variable
                try:
                    val = child.read_value()
                    line += f"  = {repr(val)}"
                except:
                    line += "  (struct)"
                    browse_all(child, depth + 1, max_depth)

            print(line)

            if nc.value in (1, 61):
                browse_all(child, depth + 1, max_depth)
        except Exception as e:
            print(f"{'  '*depth}[err: {e}]")

print(f"Connecting to {PLC}...")
with Client(url=PLC) as client:
    print("Connected.\n")

    gv = client.get_node("ns=6;s=::AsGlobalPV")

    # Browse each top-level child deeply
    for top_name in ["MM", "Station", "SystemSettings"]:
        nid = f"ns=6;s=::AsGlobalPV:{top_name}"
        print(f"\n{'='*60}")
        print(f"  {nid}")
        print(f"{'='*60}")
        try:
            n = client.get_node(nid)
            browse_all(n, depth=0, max_depth=6)
        except Exception as e:
            print(f"  Error: {e}")

    # Also check for direct children of AsGlobalPV we might have missed
    print(f"\n{'='*60}")
    print(f"  ALL direct children of ::AsGlobalPV")
    print(f"{'='*60}")
    browse_all(gv, depth=0, max_depth=1)

print("\nDone.")
