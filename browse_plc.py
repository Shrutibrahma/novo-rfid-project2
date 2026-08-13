"""Browse the B&R PLC OPC-UA address space to find real node paths."""
from asyncua.sync import Client

PLC = "opc.tcp://192.168.150.2:4840"

def browse(node, depth=0, max_depth=5, prefix=""):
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
            node_class = child.read_node_class()
            display = f"{'  '*depth}{name.Name}  [{node_id}]  class={node_class}"

            # Try to read value if it's a variable (class 2)
            if node_class.value == 2:
                try:
                    val = child.read_value()
                    display += f"  = {val}"
                except Exception as e:
                    display += f"  (read err: {e})"

            print(display)

            # Recurse into objects and folders
            if node_class.value in (1, 61):  # Object or ObjectType
                browse(child, depth + 1, max_depth, prefix + name.Name + ".")
        except Exception as e:
            print(f"{'  '*depth}[error: {e}]")

print(f"Connecting to {PLC}...")
with Client(url=PLC) as client:
    print("Connected. Browsing namespace 6 (AsGlobalPV)...\n")

    # First, browse root to find ns=6
    root = client.get_root_node()
    objects = client.get_objects_node()

    print("=== ROOT OBJECTS ===")
    browse(objects, max_depth=2)

    print("\n\n=== SEARCHING ns=6 for AsGlobalPV ===")
    # Try to directly access the AsGlobalPV parent
    try:
        gv = client.get_node("ns=6;s=::AsGlobalPV")
        print(f"Found ::AsGlobalPV -> {gv.nodeid.to_string()}")
        print("\n--- Children of AsGlobalPV (depth 3) ---")
        browse(gv, max_depth=3)
    except Exception as e:
        print(f"Cannot access ::AsGlobalPV: {e}")
        # Try without prefix
        try:
            gv = client.get_node("ns=6;s=AsGlobalPV")
            print(f"Found AsGlobalPV -> {gv.nodeid.to_string()}")
            browse(gv, max_depth=3)
        except:
            print("Also failed without ::")

    # Specifically search for keywords we need
    print("\n\n=== SEARCHING for specific patterns ===")
    keywords = ["AutoState", "PartCount", "partcount", "cycletime", "CycleTime",
                 "BatchCount", "batchcount", "PartPresent", "partpresent",
                 "SystemSettings", "Station"]
    for kw in keywords:
        for prefix in ["::AsGlobalPV:", "::AsGlobalPV::", ""]:
            nid = f"ns=6;s={prefix}{kw}"
            try:
                n = client.get_node(nid)
                val = n.read_value()
                print(f"  FOUND: {nid} = {val}")
            except:
                pass

print("\nDone.")
