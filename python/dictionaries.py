import database
from stratz_api import DICTIONARY_QUERY
import validation as v


def synchronize(connection, api):
    data = api(DICTIONARY_QUERY)["constants"]
    heroes = [(v.integer(row["id"], maximum=32767), v.optional_text(row["name"]),
               v.optional_text(row["displayName"])) for row in v.page(data["heroes"])]
    versions = [(v.integer(row["id"], maximum=32767), v.optional_text(row["name"]),
                 v.timestamp(row["asOfDateTime"])) for row in v.page(data["gameVersions"])]
    if not heroes or not versions:
        raise ValueError("STRATZ вернул пустой справочник")
    database.save_dictionaries(connection, heroes, versions)
    return len(heroes), len(versions)
