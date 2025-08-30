from pathlib import Path
import json
import utils

_named = dict()

def composes():
    global _named
    c = {}
    glob_list = list(Path('./compose').glob('*'))

    for file in glob_list:
        if file.is_file():
            c[file.stem] = json.loads(file.read_text(encoding='utf-8'))

    # processed = dict()
    # for category in c.keys():
    #     processed[category] = dict()
    #     for k, v in c[category].items():

    #         if type(v) == list:
    #             processed[category][k] = v[0]
    #         elif type(v) == dict:
    #             ...
    #         else:
    #             processed[category][k] = v


    processed = utils.dict_apply_recursive(c, value_function=lambda v: v[0] if type(v) == list else v)

    # _named = dict()
    # for category in c.keys():
    #     for k, v in c[category].items():
    #         if type(v) == list:
    #             _named[k] = v[-1]

    _named = utils.flatten_dict(c, value_function=lambda v: v[-1] if type(v) == list else v)

    return processed

def names():
    return _named

if __name__ == "__main__":
    print(composes())
    print(names())