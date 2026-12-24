from pathlib import Path

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class SchemaHook(BuildHookInterface):
    def initialize(self, version, build_data):
        root = Path(self.root)
        if not (root / "src/cli_contract/schema.json").exists():
            schema = root.parent / "spec/cli-contract.schema.json"
            build_data["force_include"][str(schema)] = "cli_contract/schema.json"
