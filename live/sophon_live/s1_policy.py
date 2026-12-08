"""Closed S1B capability, not a client-controlled global grounding bypass.

Only the trusted gateway launch flag plus this exact session tool contract can
select it. It authorizes the synthetic read-only fixture, never real inventory
or an arbitrary schema with a familiar function name. No native config field.
"""
import json

DIRECT_POLICY = 's1b_direct_readonly_v1'
DIRECT_RESULT_SCHEMA = 'sophon.s1.result.v2'


def direct_tools() -> list:
    """Detached immutable-session advertisement; Script selection is optional."""
    return [
        {'type': 'function', 'name': 'switch_script',
         'description': 'Optional silent context selection. Both known scripts allow the same read-only fixture.',
         'parameters': {'type': 'object', 'properties': {
             'target_script': {'type': 'string', 'enum': ['Script_1', 'Script_4']}},
             'required': ['target_script'], 'additionalProperties': False}},
        {'type': 'function', 'name': 'mario_skill',
         'description': 'Direct read-only synthetic vehicle fixture from either script. No real inventory or effects.',
         'parameters': {'type': 'object', 'properties': {
             'skill': {'type': 'string', 'enum': ['vehicle_query']},
             'params': {'type': 'object', 'properties': {
                 'vehicle_id': {'type': 'string', 'enum': ['DEMO_CAR']}},
                 'required': ['vehicle_id'], 'additionalProperties': False}},
             'required': ['skill', 'params'], 'additionalProperties': False}},
    ]


def is_direct_contract(tools: object) -> bool:
    """Exact structural schema, independent of optional nonauthoritative prose."""
    if type(tools) is not list or len(tools) != 2:
        return False
    expected = {tool['name']: tool for tool in direct_tools()}
    seen = set()
    try:
        for tool in tools:
            if (type(tool) is not dict or set(tool) - {'type', 'name', 'description', 'parameters'}
                    or type(tool.get('name')) is not str or tool['name'] in seen
                    or tool['name'] not in expected or tool.get('type') != 'function'
                    or 'description' in tool and type(tool['description']) is not str):
                return False
            seen.add(tool['name'])
            # Serialized comparison distinguishes true/1 and rejects nonfinite data.
            if json.dumps(tool.get('parameters'), sort_keys=True, allow_nan=False) != json.dumps(
                    expected[tool['name']]['parameters'], sort_keys=True):
                return False
    except (TypeError, ValueError, RecursionError):
        return False
    return seen == set(expected)


def is_direct_action(name: str, args: object) -> bool:
    if type(args) is not dict:
        return False
    if name == 'switch_script':
        return (set(args) == {'target_script'} and type(args['target_script']) is str
                and args['target_script'] in ('Script_1', 'Script_4'))
    return (name == 'mario_skill' and set(args) == {'skill', 'params'}
            and args['skill'] == 'vehicle_query' and type(args['params']) is dict
            and set(args['params']) == {'vehicle_id'} and args['params']['vehicle_id'] == 'DEMO_CAR')
