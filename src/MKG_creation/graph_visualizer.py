import os
from pyvis.network import Network

def visualize_graph_interactive(G, filename="graph.html"):
    """
    Create a simple interactive visualization with clickable nodes.
    """
    # Create a Pyvis network
    net = Network(
        notebook=False,
        height="750px",
        width="100%",
        directed=True,
        bgcolor="#ffffff",
        font_color="black",
        cdn_resources="in_line"
    )
    
    # -----------------------------
    # Add nodes
    # -----------------------------
    for node, data in G.nodes(data=True):
        node_type = data.get('type', 'table')
        
        if node_type == 'table':
            color = "#5DA5DA"
            size = 25
        else:
            color = "#FAA43A"
            size = 15

        label = node.split('.')[-1] if '.' in node else node

        if node_type == 'column':
            tooltip = f"{node}\nType: {node_type}"
            if 'table' in data:
                tooltip += f"\nTABLE_NAME: {data.get('table', '')}"
            if 'module' in data:
                tooltip += f"\nModule Name: {data.get('module', '')}"
            if 'ui_field' in data:
                tooltip += f"\nUI Field Name: {data.get('ui_field', '')}"
            if 'column_value' in data:
                tooltip += f"\nColumn Value: {data.get('column_value', '')}"
            if 'data_type' in data:
                tooltip += f"\nDATA_TYPES: {data.get('data_type', '')}"
            if 'detail' in data:
                tooltip += f"\nCOLUMN DETAIL: {data.get('detail', '')}"
        else:
            tooltip = f"{node}\nType: {node_type}"
            if 'detail' in data:
                tooltip += f"\nDetail: {data.get('detail', '')}"

        net.add_node(
            node,
            label=label,
            title=tooltip,
            color=color,
            size=size,
            font={'multi': True},
            widthConstraint={'maximum': 100}
        )
    
    # -----------------------------
    # Add edges
    # -----------------------------
    for s, t, data in G.edges(data=True):
        edge_type = data.get('type', '')
        
        if edge_type == 'table_relation':
            color = "#60BD68"
            width = 2
        elif edge_type == 'column_relation':
            color = "#F15854"
            width = 1.5
        else:
            color = "#BBBBBB"
            width = 0.5
        
        tooltip = f"Type: {edge_type}"
        if 'description' in data:
            tooltip += f"\nDescription: {data.get('description', '')}"

        net.add_edge(s, t, title=tooltip, color=color, width=width, arrows="to")
    
    # -----------------------------
    # Layout + Physics
    # -----------------------------
    net.set_options("""
    {
      "physics": {
        "enabled": true,
        "stabilization": {"enabled": true, "iterations": 1000},
        "barnesHut": {"gravitationalConstant": -2000, "centralGravity": 0.3}
      },
      "interaction": {
        "hover": false,
        "navigationButtons": true,
        "selectable": true
      },
      "nodes": {
        "shape": "dot",
        "font": {"multi": "html", "wrapThreshold": 3}
      }
    }
    """)
    
    # ----------------------------------------------
    # Generate HTML manually (AVOID net.show)
    # ----------------------------------------------
    html = net.generate_html()  # <- SAFE: this returns a string

    # Insert custom JS before </body>
    custom_scripts = """
    <script>
    setTimeout(function() {
        network.setOptions({physics: {enabled: false}});
    }, 5000);

    network.on("click", function(params) {
        if (params.nodes.length > 0) {
            var nodeId = params.nodes[0];
            var node = network.body.data.nodes.get(nodeId);
            alert(node.title || node.label);
        }
    });
    </script>
    """

    html = html.replace("</body>", f"{custom_scripts}</body>")

    # Write UTF-8 ALWAYS
    with open(filename, "w", encoding="utf-8") as f:
        f.write(html)

    return filename
