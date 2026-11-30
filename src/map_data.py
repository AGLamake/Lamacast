from dataclasses import dataclass
from enum import Enum
from typing import Dict

class Orientation(Enum):
    VERTICAL = "vertical"
    HORIZONTAL = "horizontal"

class FactionName(Enum):
    US = "US"
    GER = "Germany"
    RUS = "Soviet"
    GB = "Great Britain"

class Team(Enum):
    ALLIES = "Allies"
    AXIS = "Axis"

@dataclass
class Faction:
    name: str
    team: Team

@dataclass
class Map:
    id: str
    name: str
    tag: str
    pretty_name: str
    shortname: str
    allies: Faction
    axis: Faction
    orientation: Orientation

UNKNOWN_MAP_NAME = "Unknown"

MAP_LIST = (
    Map(
        id=UNKNOWN_MAP_NAME,
        name=UNKNOWN_MAP_NAME,
        tag="",
        pretty_name=UNKNOWN_MAP_NAME,
        shortname=UNKNOWN_MAP_NAME,
        allies=Faction(name=FactionName.US.value, team=Team.ALLIES),
        axis=Faction(name=FactionName.GER.value, team=Team.AXIS),
        orientation=Orientation.VERTICAL,
    ),
    Map(
        id="stmereeglise",
        name="SAINTE-MÈRE-ÉGLISE",
        tag="SME",
        pretty_name="St. Mere Eglise",
        shortname="SME",
        allies=Faction(name=FactionName.US.value, team=Team.ALLIES),
        axis=Faction(name=FactionName.GER.value, team=Team.AXIS),
        orientation=Orientation.HORIZONTAL,
    ),
    Map(
        id="stmariedumont",
        name="ST MARIE DU MONT",
        tag="BRC",
        pretty_name="St. Marie Du Mont",
        shortname="SMDM",
        allies=Faction(name=FactionName.US.value, team=Team.ALLIES),
        axis=Faction(name=FactionName.GER.value, team=Team.AXIS),
        orientation=Orientation.VERTICAL,
    ),
    Map(
        id="utahbeach",
        name="UTAH BEACH",
        tag="UTA",
        pretty_name="Utah Beach",
        shortname="Utah",
        allies=Faction(name=FactionName.US.value, team=Team.ALLIES),
        axis=Faction(name=FactionName.GER.value, team=Team.AXIS),
        orientation=Orientation.HORIZONTAL,
    ),
    Map(
        id="omahabeach",
        name="OMAHA BEACH",
        tag="OMA",
        pretty_name="Omaha Beach",
        shortname="Omaha",
        allies=Faction(name=FactionName.US.value, team=Team.ALLIES),
        axis=Faction(name=FactionName.GER.value, team=Team.AXIS),
        orientation=Orientation.HORIZONTAL,
    ),
    Map(
        id="purpleheartlane",
        name="PURPLE HEART LANE",
        tag="PHL",
        pretty_name="Purple Heart Lane",
        shortname="PHL",
        allies=Faction(name=FactionName.US.value, team=Team.ALLIES),
        axis=Faction(name=FactionName.GER.value, team=Team.AXIS),
        orientation=Orientation.VERTICAL,
    ),
    Map(
        id="carentan",
        name="CARENTAN",
        tag="CAR",
        pretty_name="Carentan",
        shortname="Carentan",
        allies=Faction(name=FactionName.US.value, team=Team.ALLIES),
        axis=Faction(name=FactionName.GER.value, team=Team.AXIS),
        orientation=Orientation.HORIZONTAL,
    ),
    Map(
        id="hurtgenforest",
        name="HÜRTGEN FOREST",
        tag="HUR",
        pretty_name="Hurtgen Forest",
        shortname="Hurtgen",
        allies=Faction(name=FactionName.US.value, team=Team.ALLIES),
        axis=Faction(name=FactionName.GER.value, team=Team.AXIS),
        orientation=Orientation.HORIZONTAL,
    ),
    Map(
        id="hill400",
        name="HILL 400",
        tag="HIL",
        pretty_name="Hill 400",
        shortname="Hill 400",
        allies=Faction(name=FactionName.US.value, team=Team.ALLIES),
        axis=Faction(name=FactionName.GER.value, team=Team.AXIS),
        orientation=Orientation.HORIZONTAL,
    ),
    Map(
        id="foy",
        name="FOY",
        tag="FOY",
        pretty_name="Foy",
        shortname="Foy",
        allies=Faction(name=FactionName.US.value, team=Team.ALLIES),
        axis=Faction(name=FactionName.GER.value, team=Team.AXIS),
        orientation=Orientation.VERTICAL,
    ),
    Map(
        id="kursk",
        name="KURSK",
        tag="KUR",
        pretty_name="Kursk",
        shortname="Kursk",
        allies=Faction(name=FactionName.RUS.value, team=Team.ALLIES),
        axis=Faction(name=FactionName.GER.value, team=Team.AXIS),
        orientation=Orientation.VERTICAL,
    ),
    Map(
        id="stalingrad",
        name="STALINGRAD",
        tag="STA",
        pretty_name="Stalingrad",
        shortname="Stalingrad",
        allies=Faction(name=FactionName.RUS.value, team=Team.ALLIES),
        axis=Faction(name=FactionName.GER.value, team=Team.AXIS),
        orientation=Orientation.HORIZONTAL,
    ),
    Map(
        id="remagen",
        name="REMAGEN",
        tag="REM",
        pretty_name="Remagen",
        shortname="Remagen",
        allies=Faction(name=FactionName.US.value, team=Team.ALLIES),
        axis=Faction(name=FactionName.GER.value, team=Team.AXIS),
        orientation=Orientation.VERTICAL,
    ),
    Map(
        id="kharkov",
        name="Kharkov",
        tag="KHA",
        pretty_name="Kharkov",
        shortname="Kharkov",
        allies=Faction(name=FactionName.RUS.value, team=Team.ALLIES),
        axis=Faction(name=FactionName.GER.value, team=Team.AXIS),
        orientation=Orientation.VERTICAL,
    ),
    Map(
        id="driel",
        name="DRIEL",
        tag="DRL",
        pretty_name="Driel",
        shortname="Driel",
        allies=Faction(name=FactionName.GB.value, team=Team.ALLIES),
        axis=Faction(name=FactionName.GER.value, team=Team.AXIS),
        orientation=Orientation.VERTICAL,
    ),
    Map(
        id="elalamein",
        name="EL ALAMEIN",
        tag="ELA",
        pretty_name="El Alamein",
        shortname="Alamein",
        allies=Faction(name=FactionName.GB.value, team=Team.ALLIES),
        axis=Faction(name=FactionName.GER.value, team=Team.AXIS),
        orientation=Orientation.HORIZONTAL,
    ),
    Map(
        id="mortain",
        name="MORTAIN",
        tag="MOR",
        pretty_name="Mortain",
        shortname="Mortain",
        allies=Faction(name=FactionName.US.value, team=Team.ALLIES),
        axis=Faction(name=FactionName.GER.value, team=Team.AXIS),
        orientation=Orientation.HORIZONTAL,
    ),
    Map(
        id="elsenbornridge",
        name="ELSENBORN RIDGE",
        tag="EBR",
        pretty_name="Elsenborn Ridge",
        shortname="Elsenborn",
        allies=Faction(name=FactionName.US.value, team=Team.ALLIES),
        axis=Faction(name=FactionName.GER.value, team=Team.AXIS),
        orientation=Orientation.VERTICAL,
    ),
    Map(
        id="tobruk",
        name="TOBRUK",
        tag="TBK",
        pretty_name="Tobruk",
        shortname="Tobruk",
        allies=Faction(name=FactionName.GB.value, team=Team.ALLIES),
        axis=Faction(name=FactionName.GER.value, team=Team.AXIS),
        orientation=Orientation.HORIZONTAL,
    ),
    Map(
        id="smolensk",
        name="SMOLENSK",
        tag="SMO",
        pretty_name="Smolensk",
        shortname="Smolensk",
        allies=Faction(name=FactionName.RUS.value, team=Team.ALLIES),
        axis=Faction(name=FactionName.GER.value, team=Team.AXIS),
        orientation=Orientation.HORIZONTAL,
    ),
)

MAPS: Dict[str, Map] = {}
for m in MAP_LIST:
    if m.id: MAPS[m.id.lower()] = m
    if m.tag: MAPS[m.tag.lower()] = m
    if m.shortname: MAPS[m.shortname.lower()] = m

def resolve_map_data(raw_name: str) -> Map:
    """Helper to find Map data from potentially complex HLL map string."""
    if not raw_name:
        return MAPS.get(UNKNOWN_MAP_NAME.lower())
    
    # 1. Clean common HLL prefixes and suffixes
    clean_name = raw_name.lower().replace("official_", "")
    
    # 2. Try direct lookup of normalized name
    # Handle cases like "phl_l_1944" -> "phl"
    parts = clean_name.split('_')
    
    # Try combinations (first part, or whole thing)
    candidates = [clean_name, parts[0]]
    
    # Remove standard game mode suffixes for lookup
    for candidate in list(candidates):
        for suffix in ["_town", "_night", "_day", "_morning", "_rain", "_fog", "_warfare", "_offensive"]:
            if candidate.endswith(suffix):
                candidates.append(candidate.replace(suffix, ""))

    for c in candidates:
        if c in MAPS:
            return MAPS[c]
            
    # Fallback to fuzzy search in keys
    for key, m in MAPS.items():
        if key in clean_name:
            return m
            
    return MAPS.get(UNKNOWN_MAP_NAME.lower())
