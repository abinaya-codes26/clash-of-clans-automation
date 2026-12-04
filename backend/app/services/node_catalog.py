from app.schemas.nodes import NodeCatalogItem, NodePort


NODE_CATALOG: list[NodeCatalogItem] = [
    NodeCatalogItem(
        type="manual_start",
        label="Manual Start",
        description="Starts the workflow when a user starts it manually.",
        category="Triggers",
        inputs=[],
        outputs=[NodePort(id="out", label="Next")],
        config={"required": [], "properties": {}},
    ),
    NodeCatalogItem(
        type="scheduled",
        label="Scheduled",
        description="Starts the workflow on a schedule.",
        category="Triggers",
        inputs=[],
        outputs=[NodePort(id="out", label="Next")],
        config={
            "required": ["schedule"],
            "properties": {
                "schedule": {"type": "string", "minLength": 1, "description": "Cron expression or schedule name"}
            },
        },
    ),
    NodeCatalogItem(
        type="army_ready",
        label="Army Ready",
        description="Checks whether the army is ready for a raid.",
        category="Game Checks",
        inputs=[NodePort(id="in", label="Input")],
        outputs=[NodePort(id="yes", label="YES"), NodePort(id="no", label="NO")],
        config={
            "required": [],
            "properties": {
                "minimum_troops": {"type": "integer", "minimum": 0},
                "minimum_hero_health": {"type": "integer", "minimum": 0, "maximum": 100}
            },
        },
    ),
    NodeCatalogItem(
        type="search_match",
        label="Search Match",
        description="Searches for a Clash of Clans match.",
        category="Game Checks",
        inputs=[NodePort(id="in", label="Input")],
        outputs=[NodePort(id="found", label="Match found"), NodePort(id="not_found", label="Not found")],
        config={
            "required": [],
            "properties": {
                "town_hall_min": {"type": "integer", "minimum": 1, "maximum": 17},
                "town_hall_max": {"type": "integer", "minimum": 1, "maximum": 17},
                "loot_threshold": {"type": "integer", "minimum": 0}
            },
        },
    ),
    NodeCatalogItem(
        type="loot_condition",
        label="Loot Condition",
        description="Checks whether available loot meets a condition.",
        category="Game Checks",
        inputs=[NodePort(id="in", label="Input")],
        outputs=[NodePort(id="yes", label="YES"), NodePort(id="no", label="NO")],
        config={
            "required": ["minimum_loot"],
            "properties": {
                "minimum_loot": {"type": "integer", "minimum": 0},
                "resource_type": {"type": "string", "enum": ["gold", "elixir", "dark_elixir", "combined"]}
            },
        },
    ),
    NodeCatalogItem(
        type="condition",
        label="Condition",
        description="Splits the workflow based on a condition.",
        category="Logic",
        inputs=[NodePort(id="in", label="Input")],
        outputs=[NodePort(id="yes", label="YES"), NodePort(id="no", label="NO")],
        config={
            "required": ["expression"],
            "properties": {"expression": {"type": "string", "minLength": 1}},
        },
    ),
    NodeCatalogItem(
        type="loop",
        label="Loop",
        description="Repeats connected work until a limit or exit condition is reached.",
        category="Logic",
        inputs=[NodePort(id="in", label="Input")],
        outputs=[NodePort(id="loop", label="Loop"), NodePort(id="exit", label="Exit")],
        config={
            "required": ["maximum_iterations", "exit_condition"],
            "properties": {
                "maximum_iterations": {"type": "integer", "minimum": 1, "maximum": 1000},
                "delay_seconds": {"type": "number", "minimum": 0},
                "exit_condition": {"type": "string", "minLength": 1}
            },
        },
    ),
    NodeCatalogItem(
        type="delay",
        label="Delay",
        description="Waits for a configured duration before continuing.",
        category="Logic",
        inputs=[NodePort(id="in", label="Input")],
        outputs=[NodePort(id="out", label="Next")],
        config={
            "required": ["duration_seconds"],
            "properties": {"duration_seconds": {"type": "number", "minimum": 0}},
        },
    ),
    NodeCatalogItem(
        type="custom_script",
        label="Custom Script",
        description="Runs a configured custom workflow script.",
        category="Logic",
        inputs=[NodePort(id="in", label="Input")],
        outputs=[NodePort(id="out", label="Next")],
        config={
            "required": ["script"],
            "properties": {"script": {"type": "string", "minLength": 1}},
        },
    ),
    NodeCatalogItem(
        type="deploy_army",
        label="Deploy Army",
        description="Configures an army deployment action.",
        category="Actions",
        inputs=[NodePort(id="in", label="Input")],
        outputs=[NodePort(id="out", label="Next")],
        config={
            "required": ["strategy"],
            "properties": {
                "strategy": {"type": "string", "enum": ["balanced", "trophy", "loot"]},
                "deployment_delay_seconds": {"type": "number", "minimum": 0}
            },
        },
    ),
    NodeCatalogItem(
        type="return_and_retrain",
        label="Return & Retrain",
        description="Returns to the village and retrains troops.",
        category="Actions",
        inputs=[NodePort(id="in", label="Input")],
        outputs=[NodePort(id="out", label="Next")],
        config={
            "required": [],
            "properties": {
                "wait_for_completion": {"type": "boolean", "default": True},
                "retrain_heroes": {"type": "boolean", "default": True}
            },
        },
    ),
    NodeCatalogItem(
        type="village_management",
        label="Village Management",
        description="Configures a village management action.",
        category="Actions",
        inputs=[NodePort(id="in", label="Input")],
        outputs=[NodePort(id="out", label="Next")],
        config={
            "required": ["action"],
            "properties": {
                "action": {"type": "string", "enum": ["collect_resources", "claim_achievements", "clean_obstacles"]}
            },
        },
    ),
    NodeCatalogItem(
        type="upgrade_walls",
        label="Upgrade Walls",
        description="Configures wall upgrade automation settings.",
        category="Actions",
        inputs=[NodePort(id="in", label="Input")],
        outputs=[NodePort(id="out", label="Next")],
        config={
            "required": [],
            "properties": {
                "resource_type": {"type": "string", "enum": ["gold", "elixir"]},
                "minimum_resource": {"type": "integer", "minimum": 0}
            },
        },
    ),

    # Compatibility aliases for existing clients.
    NodeCatalogItem(
        type="start", label="Start", description="Legacy manual start alias.", category="Triggers",
        inputs=[], outputs=[NodePort(id="out", label="Next")], config={"required": [], "properties": {}},
    ),
    NodeCatalogItem(
        type="find_target", label="Find Target", description="Legacy match search alias.", category="Game Checks",
        inputs=[NodePort(id="in", label="Input")],
        outputs=[NodePort(id="found", label="Match found"), NodePort(id="not_found", label="Not found")],
        config={
            "required": ["town_hall_level"],
            "properties": {"town_hall_level": {"type": "integer", "minimum": 1, "maximum": 17}},
        },
    ),
    NodeCatalogItem(
        type="deploy_troops", label="Deploy Troops", description="Legacy army deployment alias.", category="Actions",
        inputs=[NodePort(id="in", label="Input")],
        outputs=[NodePort(id="out", label="Next")],
        config={
            "required": ["strategy"],
            "properties": {"strategy": {"type": "string", "enum": ["balanced", "trophy", "loot"]}},
        },
    ),
    NodeCatalogItem(
        type="stop", label="Stop", description="Legacy workflow stop node.", category="Actions",
        inputs=[NodePort(id="in", label="Input")], outputs=[], config={"required": [], "properties": {}},
    ),
]


def get_node_catalog() -> list[NodeCatalogItem]:
    return NODE_CATALOG
