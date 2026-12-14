#!/usr/bin/env python3
"""Validate Berserk JSON packages and their mod_tileset sprite references."""

from __future__ import annotations

import argparse
import gettext
import json
import re
import struct
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parents[1]
MODS_DIR = ROOT / "mods"
CONTENT_MOD_ID = "Berserk"
GRAPHICS_MOD_ID = "Berserk_chibi_tileset"
BASE_TILESET_IDS = ["UltimateCataclysm"]
OVERMAP_TILESETS = {
    "berserk_overmap_ultica.json": ("UltimateCataclysm", 1.0),
    "berserk_overmap_larwick.json": ("Larwick Overmap", 0.5),
}
LOCALES = ("ru", "zh_CN")


class ValidationError(Exception):
    pass


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValidationError(f"{path.relative_to(ROOT)}: invalid JSON: {error}") from error


def top_level_objects(path: Path) -> list[dict[str, Any]]:
    data = read_json(path)
    objects = data if isinstance(data, list) else [data]
    if not objects or not all(isinstance(entry, dict) for entry in objects):
        raise ValidationError(
            f"{path.relative_to(ROOT)}: top level must be an object or a non-empty array of objects"
        )
    return objects


def validate_legacy_item_types(path: Path, objects: list[dict[str, Any]]) -> None:
    """Reject the legacy dispatch type from the owner's 0.I load failure.

    This is a targeted loader guard, not a full native ITEM schema validator.
    TOOL is an ITEM subtype, not the replacement top-level dispatch type.
    """
    for entry in objects:
        if entry.get("type") == "GENERIC":
            raise ValidationError(
                f"{path.relative_to(ROOT)}: item {entry.get('id')!r} has unsupported "
                "top-level type GENERIC in CDDA 0.I; use ITEM and any needed subtypes"
            )


def validate_mission_dialogue(path: Path, objects: list[dict[str, Any]]) -> None:
    """Mirror mission_type::load's NPC-origin dialogue requirement in 0.I.

    Missing dialogue becomes an empty native JsonObject, hence the unhelpful
    '<unknown source file> ... missing describe' error. Inherited definitions
    can inherit these strings; resolving their parents is outside this guard.
    """
    npc_origins = {"ORIGIN_ANY_NPC", "ORIGIN_OPENER_NPC", "ORIGIN_SECONDARY"}
    fields = ("describe", "offer", "accepted", "rejected", "advice", "inquire",
              "success", "success_lie", "failure")
    for entry in objects:
        if entry.get("type") != "mission_definition" or "copy-from" in entry:
            continue
        if not npc_origins.intersection(entry.get("origins", [])):
            continue
        dialogue = entry.get("dialogue", {})
        for field in fields:
            value = dialogue.get(field) if isinstance(dialogue, dict) else None
            translated = isinstance(value, dict) and isinstance(value.get("str"), str)
            if not isinstance(value, str) and not translated:
                raise ValidationError(
                    f"{path.relative_to(ROOT)}: NPC-origin mission {entry.get('id')!r} "
                    f"requires dialogue.{field} in CDDA 0.I"
                )


def validate_mapgen_update_effects(path: Path, objects: list[dict[str, Any]]) -> None:
    """CDDA 0.I-1 only reads mapgen_update as a string or an array, not an object."""
    def visit(value: Any) -> None:
        if isinstance(value, list):
            for element in value:
                visit(element)
        elif isinstance(value, dict):
            for key, element in value.items():
                if key == "mapgen_update" and not (
                    isinstance(element, str) or isinstance(element, list)
                ):
                    raise ValidationError(
                        f"{path.relative_to(ROOT)}: mapgen_update must be a string or array in CDDA 0.I-1"
                    )
                visit(element)

    for entry in objects:
        if entry.get("type") == "effect_on_condition":
            visit(entry)


def validate_mapgen_method(path: Path, objects: list[dict[str, Any]]) -> None:
    """The 0.I mapgen loader selects object/builtin directly, without method."""
    for entry in objects:
        if entry.get("type") == "mapgen" and "method" in entry:
            raise ValidationError(
                f"{path.relative_to(ROOT)}: mapgen {entry.get('om_terrain', entry.get('update_mapgen_id'))!r} "
                "has obsolete top-level method; use object or builtin directly"
            )


def validate_furniture_required_fields(path: Path, objects: list[dict[str, Any]]) -> None:
    """CDDA 0.I-1 requires both movement fields on standalone furniture."""
    for entry in objects:
        if entry.get("type") != "furniture" or "copy-from" in entry:
            continue
        for field in ("move_cost_mod", "required_str"):
            value = entry.get(field)
            if not isinstance(value, int) or isinstance(value, bool):
                raise ValidationError(
                    f"{path.relative_to(ROOT)}: furniture {entry.get('id')!r} "
                    f"requires integer {field} in CDDA 0.I-1"
                )


def validate_recipe_activity_level(path: Path, objects: list[dict[str, Any]]) -> None:
    """recipe::load in CDDA 0.I requires exertion unless inherited.

    This checks the mandatory string, not the complete native recipe schema
    or resolution of copy-from definitions.
    """
    for entry in objects:
        if entry.get("type") not in {"recipe", "uncraft", "practice", "nested_category"}:
            continue
        if "activity_level" not in entry and "copy-from" in entry:
            continue
        value = entry.get("activity_level")
        if not isinstance(value, str) or not value.strip():
            identity = entry.get("id", entry.get("abstract", entry.get("result")))
            raise ValidationError(
                f"{path.relative_to(ROOT)}: {entry['type']} {identity!r} "
                "requires non-empty string activity_level in CDDA 0.I-1"
            )


def validate_monster_attacks(path: Path, objects: list[dict[str, Any]]) -> None:
    """Required cooldown and attack actor names from the 0.I-1 factory."""
    for entry in objects:
        if entry.get("type") != "monster_attack" or "copy-from" in entry:
            continue
        value = entry.get("cooldown")
        if not isinstance(value, (int, float, dict)) or isinstance(value, bool):
            raise ValidationError(
                f"{path.relative_to(ROOT)}: monster_attack {entry.get('id')!r} "
                "requires cooldown in CDDA 0.I-1"
            )
        actor = entry.get("attack_type", "monster_attack")
        if actor not in {"monster_attack", "leap", "melee", "bite", "gun", "spell"}:
            raise ValidationError(
                f"{path.relative_to(ROOT)}: monster_attack {entry.get('id')!r} "
                f"has unsupported attack_type {actor!r} in CDDA 0.I-1"
            )
        if actor == "spell" and not (
            isinstance(entry.get("spell_data"), dict)
            and isinstance(entry["spell_data"].get("id"), str)
        ):
            raise ValidationError(
                f"{path.relative_to(ROOT)}: spell attack {entry.get('id')!r} "
                "requires spell_data with an id in CDDA 0.I-1"
            )


def validate_math_actor_scopes(path: Path, objects: list[dict[str, Any]]) -> None:
    """Check actor namespace mistakes, not the complete native math grammar.

    JSON effects use npc_* keys, but math uses n_* for the beta actor.
    Single-letter variable scopes are u, n, and v; globals are unprefixed.
    """
    def visit(value):
        if isinstance(value, list):
            for child in value:
                visit(child)
        elif isinstance(value, dict):
            for key, child in value.items():
                if key == "math" and isinstance(child, list):
                    for expression in child:
                        if not isinstance(expression, str):
                            continue
                        stripped = re.sub(r"'[^']*'|\"[^\"]*\"", "", expression)
                        for match in re.finditer(r"\b(?:npc_\w+|[A-Za-z]_\w+)\b", stripped):
                            token = match.group()
                            is_function = stripped[match.end():].lstrip().startswith("(")
                            if token.startswith("npc_") or (not is_function and token[0] not in "unv"):
                                raise ValidationError(
                                    f"{path.relative_to(ROOT)}: unsupported math scope in {token!r}; "
                                    "use n_* for beta actor, u_* for alpha, and unprefixed globals"
                                )
                else:
                    visit(child)
    visit(objects)


def validate_delayed_eocs(objects_by_file: dict[Path, list[dict[str, Any]]]) -> None:
    """The 0.I-1 run_eocs queue only accepts activation EOCs."""
    eocs: dict[str, dict[str, Any]] = {}
    queued: list[tuple[Path, Any]] = []

    def visit(path: Path, value: Any) -> None:
        if isinstance(value, list):
            for child in value:
                visit(path, child)
        elif isinstance(value, dict):
            raw_targets = value.get("run_eocs")
            if raw_targets is not None:
                targets = raw_targets if isinstance(raw_targets, list) else [raw_targets]
                if "time_in_future" in value:
                    queued.extend((path, target) for target in targets)
                for target in targets:
                    if isinstance(target, dict) and isinstance(target.get("id"), str):
                        eocs[target["id"]] = target
            for child in value.values():
                visit(path, child)

    for path, objects in objects_by_file.items():
        for obj in objects:
            if obj.get("type") == "effect_on_condition":
                eocs[obj["id"]] = obj
        visit(path, objects)

    for path, target in queued:
        eoc = eocs.get(target) if isinstance(target, str) else target
        if not isinstance(eoc, dict) or "id" not in eoc:
            continue  # Variable target, or a reference defined in a dependency.
        kind = "RECURRING" if "recurrence" in eoc else eoc.get("eoc_type", "ACTIVATION")
        if kind != "ACTIVATION":
            raise ValidationError(
                f"{path.relative_to(ROOT)}: time_in_future cannot queue {kind} EOC {eoc['id']!r}"
            )


def validate_dynamic_lines(path: Path, objects: list[dict[str, Any]]) -> None:
    """Reject unsupported conditional wrappers in 0.I-1 talk-topic lines.

    dynamic_line_t(JsonObject) in src/npctalk.cpp accepts a dialogue condition
    directly, with yes/no branches. EOC's if wrapper and logical combinators
    are not line conditions. This checks that known incompatibility only;
    it does not implement the full native dialogue loader.
    """
    def visit(line: Any) -> None:
        if isinstance(line, list):
            for part in line:
                visit(part)
        elif isinstance(line, dict):
            unsupported = {"if", "and", "or", "not"}.intersection(line)
            if unsupported:
                raise ValidationError(
                    f"{path.relative_to(ROOT)}: dynamic_line does not support "
                    f"{', '.join(sorted(unsupported))} in CDDA 0.I-1; "
                    "put a single dialogue condition directly beside yes/no"
                )
            for field in ("yes", "no", "concatenate"):
                if field in line:
                    visit(line[field])

    for entry in objects:
        if entry.get("type") == "talk_topic":
            visit(entry.get("dynamic_line"))


def validate_turn_cost_durations(path: Path, objects: list[dict[str, Any]]) -> None:
    """Check literal turn_cost strings against 0.I-1's time_duration units.

    The '1 sec' documentation example is not accepted by calendar.cpp's unit
    list. units.h consumes its 's', then rejects the leftover 'ec'. Integers,
    variable objects and ranges remain the native loader's responsibility.
    """
    quantity = re.compile(
        r"(?: *[+-]?[0-9]+ *(?:turns|turn|t|seconds|second|s|"
        r"minutes|minute|m|hours|hour|h|days|day|d))+ *"
    )

    def check(value: Any) -> None:
        if isinstance(value, str) and value != "infinite" and not quantity.fullmatch(value):
            raise ValidationError(
                f"{path.relative_to(ROOT)}: invalid turn_cost duration {value!r} "
                "in CDDA 0.I-1; use e.g. '1 second', not '1 sec'"
            )
        if isinstance(value, list):
            for part in value:
                check(part)

    def visit(value: Any) -> None:
        if isinstance(value, list):
            for part in value:
                visit(part)
        elif isinstance(value, dict):
            for key, part in value.items():
                if key == "turn_cost":
                    check(part)
                visit(part)

    visit(objects)


def validate_query_defaults(path: Path, objects: list[dict[str, Any]]) -> None:
    """0.I-1 conditional_fun::f_query requires a boolean default.

    The avatar sees a yes/no prompt; default is returned for other talkers.
    Even avatar-only queries must provide it because loading reads it first.
    """
    def visit(value: Any) -> None:
        if isinstance(value, list):
            for part in value:
                visit(part)
        elif isinstance(value, dict):
            if ("u_query" in value or "npc_query" in value) and not isinstance(
                value.get("default"), bool
            ):
                raise ValidationError(
                    f"{path.relative_to(ROOT)}: u_query/npc_query requires "
                    "a boolean default in CDDA 0.I-1"
                )
            for part in value.values():
                visit(part)

    visit(objects)


def validate_om_location_conditions(path: Path, objects: list[dict[str, Any]]) -> None:
    """Actor/point location conditions compare directionless names in 0.I-1.

    Mission target_params instead search actual terrain IDs: do not normalize
    those. NO_ROTATE does not bypass oter_no_dir_or_connections.
    """
    fields = {"overmap_at_point", "u_at_om_location", "npc_at_om_location",
              "u_near_om_location", "npc_near_om_location"}

    def visit(value: Any) -> None:
        if isinstance(value, list):
            for child in value:
                visit(child)
        elif isinstance(value, dict):
            for key, child in value.items():
                if (key in fields and isinstance(child, str)
                        and child.startswith("berserk_")
                        and child.endswith(("_north", "_west", "_south", "_east"))):
                    raise ValidationError(
                        f"{path.relative_to(ROOT)}: {key} compares a directionless "
                        f"terrain name in CDDA 0.I-1, not {child!r}"
                    )
                visit(child)

    visit(objects)


def validate_location_target_params(path: Path, objects: list[dict[str, Any]]) -> None:
    """Only fields read by 0.I-1 mission_util::parse_mission_om_target.

    create_if_necessary is a C++ struct member, not a JSON member. In this
    release a search of revealed sites uses must_see to prevent creation.
    """
    allowed = {
        "om_terrain", "om_terrain_match_type", "origin_npc", "om_terrain_replace",
        "om_special", "reveal_radius", "must_see", "cant_see", "random",
        "search_range", "min_distance", "offset_x", "offset_y", "offset_z", "z", "var",
    }
    def check(params: Any, context: str) -> None:
        if not isinstance(params, dict):
            raise ValidationError(
                f"{path.relative_to(ROOT)}: {context} must be an object in CDDA 0.I-1"
            )
        unknown = set(params) - allowed - {"//"}
        if unknown:
            raise ValidationError(
                f"{path.relative_to(ROOT)}: unsupported 0.I-1 {context}: {sorted(unknown)}"
            )
        # mission_target_params::random defaults to false. The native JSON
        # parser rejects an explicit search_range unless random is true.
        if "search_range" in params and params.get("random", False) is not True:
            raise ValidationError(
                f"{path.relative_to(ROOT)}: {context} search_range requires random: true "
                "in CDDA 0.I-1; omit search_range for a nearest-target search"
            )

    def visit(value):
        if isinstance(value, list):
            for child in value:
                visit(child)
        elif isinstance(value, dict):
            if any(key in value for key in ("u_location_variable", "npc_location_variable")):
                check(value.get("target_params", {}), "target_params")
            if "assign_mission_target" in value:
                check(value["assign_mission_target"], "assign_mission_target")
            for child in value.values():
                visit(child)
    visit(objects)


def validate_early_map_ids(objects_by_file: dict[Path, list[dict[str, Any]]]) -> None:
    """Catch mod-local map IDs converted before their definition is loaded.

    Terrain and furniture do not finalize forward inheritance in 0.I-1;
    palettes eagerly resolve their terrain/furniture IDs. Vanilla IDs are
    outside this check, since this mod does not own their load order.
    """
    local = {kind: {o["id"] for entries in objects_by_file.values() for o in entries
                    if o.get("type") == kind and isinstance(o.get("id"), str)}
             for kind in ("terrain", "furniture")}
    loaded = {kind: set() for kind in local}
    for path, entries in objects_by_file.items():
        for obj in entries:
            kind = obj.get("type")
            if kind in local:
                parent = obj.get("copy-from")
                if parent in local[kind] and parent not in loaded[kind]:
                    raise ValidationError(f"{path.relative_to(ROOT)}: {kind} {obj.get('id')} copies unloaded {parent}")
                loaded[kind].add(obj["id"])
            if kind == "palette":
                for category in local:
                    for value in obj.get(category, {}).values():
                        if isinstance(value, str) and value in local[category] and value not in loaded[category]:
                            raise ValidationError(f"{path.relative_to(ROOT)}: palette resolves unloaded {category} {value}")


def validate_known_loot_migrations(path: Path, objects: list[dict[str, Any]]) -> None:
    """Guard the confirmed 0.I-1 loot failures without guessing other item types.

    Solid bread, jerky and aspirin are individual items, not charge stacks.
    Liquids, tools and magazines can still legitimately specify charges.
    This is not a complete native item-ID or inheritance validator.
    """
    def visit(value: Any, in_group: bool = False) -> None:
        if isinstance(value, list):
            for child in value:
                visit(child, in_group)
        elif isinstance(value, dict):
            item = value.get("item") if in_group else None
            if isinstance(item, str) and item in {"bread", "jerky", "aspirin"} and "charges" in value:
                raise ValidationError(
                    f"{path.relative_to(ROOT)}: loot item {item!r} requires count, not charges"
                )
            if item == "rag" or any(
                value.get(key) == "rag" for key in ("map_spawn_item", "u_spawn_item", "npc_spawn_item")
            ):
                raise ValidationError(
                    f"{path.relative_to(ROOT)}: obsolete loot item 'rag'; use 'scrap_cotton'"
                )
            for child in value.values():
                visit(child, in_group)

    for entry in objects:
        visit(entry, entry.get("type") == "item_group")


def png_size(path: Path) -> tuple[int, int]:
    try:
        with path.open("rb") as image:
            header = image.read(24)
    except OSError as error:
        raise ValidationError(f"{path.relative_to(ROOT)}: cannot read PNG: {error}") from error
    if len(header) != 24 or header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR":
        raise ValidationError(f"{path.relative_to(ROOT)}: not a valid PNG header")
    return struct.unpack(">II", header[16:24])


def sprite_indexes(value: Any) -> Iterable[int]:
    if isinstance(value, int) and not isinstance(value, bool):
        yield value
    elif isinstance(value, list):
        for entry in value:
            if isinstance(entry, int) and not isinstance(entry, bool):
                yield entry


def tile_ids(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        yield from (entry for entry in value if isinstance(entry, str))


def underlying_object_id(tile_id: str) -> str:
    # Native character overlays may have separate male and female variants.
    for prefix in ("overlay_female_", "overlay_male_"):
        if tile_id.startswith(prefix):
            tile_id = "overlay_" + tile_id.removeprefix(prefix)
            break
    # CDDA 0.I-1 checks the empty-variant ID before the active-bionic base ID.
    if tile_id.startswith("overlay_mutation_active_") and tile_id.endswith("_var_"):
        tile_id = tile_id[:-5]
    for prefix in (
        "overlay_worn_", "overlay_wielded_", "overlay_mutation_active_", "overlay_mutation_"
    ):
        if tile_id.startswith(prefix):
            return tile_id.removeprefix(prefix)
    return tile_id


def load_expected_extra_compatibility() -> list[str]:
    path = ROOT / "tools" / "tileset" / "tileset_compatibility.txt"
    data = read_json(path)
    if not isinstance(data, list) or not data or not all(isinstance(entry, str) for entry in data):
        raise ValidationError(
            "tools/tileset/tileset_compatibility.txt: expected a non-empty JSON array of strings"
        )
    if len(data) != len(set(data)):
        raise ValidationError("tools/tileset/tileset_compatibility.txt: duplicate tileset IDs")
    return data


def validate_modinfo(package: Path, objects_by_file: dict[Path, list[dict[str, Any]]]) -> str:
    modinfo_path = package / "modinfo.json"
    if modinfo_path not in objects_by_file:
        raise ValidationError(f"{package.relative_to(ROOT)}: missing modinfo.json")
    entries = [entry for entry in objects_by_file[modinfo_path] if entry.get("type") == "MOD_INFO"]
    if len(entries) != 1 or not isinstance(entries[0].get("id"), str):
        raise ValidationError(f"{modinfo_path.relative_to(ROOT)}: expected exactly one MOD_INFO with an id")
    return entries[0]["id"]


def validate_translation_catalogs(package: Path) -> int:
    """Ensure the release contains usable catalogs for both non-English locales."""
    mod_id = package.name
    example = (
        ("profession_male", "Berserker after the Eclipse")
        if mod_id == CONTENT_MOD_ID
        else (None, "Berserk: Extended tileset (Chibi / MSX+ / Undead)")
    )
    for locale in LOCALES:
        path = package / "lang" / "mo" / locale / "LC_MESSAGES" / f"{mod_id}.mo"
        try:
            with path.open("rb") as catalog_file:
                catalog = gettext.GNUTranslations(catalog_file)
        except (OSError, ValueError) as error:
            raise ValidationError(f"{path.relative_to(ROOT)}: missing or invalid catalog: {error}") from error
        if catalog.info().get("language") != locale:
            raise ValidationError(f"{path.relative_to(ROOT)}: expected language {locale!r}")
        context, source = example
        translation = catalog.pgettext(context, source) if context else catalog.gettext(source)
        if translation == source:
            raise ValidationError(f"{path.relative_to(ROOT)}: missing translation for {source!r}")
    return len(LOCALES)


def validate_tileset(
    package: Path,
    path: Path,
    definition: dict[str, Any],
    expected_compatibility: list[str],
    known_ids: set[str],
) -> tuple[int, int]:
    errors: list[str] = []
    compatibility = definition.get("compatibility")
    if compatibility != expected_compatibility:
        errors.append(
            f"compatibility is {compatibility!r}; expected {expected_compatibility!r}"
        )

    sheets = definition.get("tiles-new")
    if not isinstance(sheets, list) or not sheets:
        errors.append("tiles-new must be a non-empty array")
        sheets = []
    elif len({sheet.get("file") for sheet in sheets if isinstance(sheet, dict)
              and isinstance(sheet.get("file"), str)}) > 1:
        # In CDDA 0.I-1, fg indexes in one mod_tileset share an atlas offset.
        # A second PNG with fg: 0 would silently display the first PNG instead.
        errors.append("split distinct sprite files into separate mod_tileset definitions")

    checked_sheets = 0
    checked_tiles = 0
    for sheet_number, sheet in enumerate(sheets, start=1):
        if not isinstance(sheet, dict):
            errors.append(f"tiles-new[{sheet_number - 1}] is not an object")
            continue
        relative_image = sheet.get("file")
        sprite_width = sheet.get("sprite_width")
        sprite_height = sheet.get("sprite_height")
        if not isinstance(relative_image, str):
            errors.append(f"sheet {sheet_number}: file must be a string")
            continue
        if not isinstance(sprite_width, int) or sprite_width <= 0:
            errors.append(f"sheet {sheet_number}: sprite_width must be a positive integer")
            continue
        if not isinstance(sprite_height, int) or sprite_height <= 0:
            errors.append(f"sheet {sheet_number}: sprite_height must be a positive integer")
            continue

        image_path = package / relative_image
        if not image_path.is_file():
            errors.append(f"sheet {sheet_number}: missing image {relative_image}")
            continue
        try:
            width, height = png_size(image_path)
        except ValidationError as error:
            errors.append(str(error))
            continue
        if width % sprite_width or height % sprite_height:
            errors.append(
                f"sheet {sheet_number}: {relative_image} is {width}x{height}, not divisible by "
                f"{sprite_width}x{sprite_height}"
            )
            continue
        frame_count = (width // sprite_width) * (height // sprite_height)
        checked_sheets += 1

        tiles = sheet.get("tiles")
        if not isinstance(tiles, list) or not tiles:
            errors.append(f"sheet {sheet_number}: tiles must be a non-empty array")
            continue
        for tile_number, tile in enumerate(tiles, start=1):
            if not isinstance(tile, dict):
                errors.append(f"sheet {sheet_number}, tile {tile_number}: entry is not an object")
                continue
            ids = list(tile_ids(tile.get("id")))
            if not ids:
                errors.append(f"sheet {sheet_number}, tile {tile_number}: id is missing")
            for tile_id in ids:
                if underlying_object_id(tile_id) not in known_ids:
                    errors.append(
                        f"sheet {sheet_number}, tile {tile_number}: unknown game object id {tile_id!r}"
                    )
            for key in ("fg", "bg"):
                for index in sprite_indexes(tile.get(key)):
                    if index < 0 or index >= frame_count:
                        errors.append(
                            f"sheet {sheet_number}, tile {tile_number}: {key} index {index} outside "
                            f"0..{frame_count - 1} for {relative_image}"
                        )
            checked_tiles += len(ids)

    if errors:
        details = "\n  - ".join(errors)
        raise ValidationError(f"{path.relative_to(ROOT)}:\n  - {details}")
    return checked_sheets, checked_tiles


def validate_overmap_sheet(
    path: Path, sheets: list[dict[str, Any]], scale: float, terrain_ids: set[str]
) -> dict[str, int]:
    if len(sheets) != 1:
        raise ValidationError(f"{path.name}: expected a single overmap atlas")
    sheet = sheets[0]
    if (sheet["sprite_width"], sheet["sprite_height"]) != (32, 32) or (
        sheet.get("pixelscale", 1.0) != scale
        or sheet["file"] != "tileset/berserk_overmap.png"
    ):
        raise ValidationError(f"{path.name}: incorrect overmap atlas or scale")
    bindings = {}
    for tile in sheet["tiles"]:
        if not isinstance(tile["id"], str) or type(tile.get("fg")) is not int:
            raise ValidationError(f"{path.name}: expected one sprite index per terrain ID")
        bindings[tile["id"]] = tile["fg"]
    if (bindings.keys() != terrain_ids or len(bindings) != len(sheet["tiles"])
            or set(bindings.values()) != set(range(len(terrain_ids)))):
        raise ValidationError(f"{path.name}: expected one frame per overmap terrain")
    return bindings


def validate_repository(root: Path = ROOT) -> dict[str, int]:
    global ROOT, MODS_DIR
    ROOT = root.resolve()
    MODS_DIR = ROOT / "mods"
    if not MODS_DIR.is_dir():
        raise ValidationError(f"{MODS_DIR}: mods directory does not exist")

    packages = sorted(path.parent for path in MODS_DIR.glob("*/modinfo.json"))
    if not packages:
        raise ValidationError("no mod packages found under mods/")

    objects_by_package: dict[Path, dict[Path, list[dict[str, Any]]]] = {}
    json_count = 0
    for package in packages:
        package_objects: dict[Path, list[dict[str, Any]]] = {}
        for path in sorted(package.rglob("*.json"), key=lambda p: (len(p.relative_to(package).parts), p.as_posix())):
            objects = top_level_objects(path)
            validate_legacy_item_types(path, objects)
            validate_mission_dialogue(path, objects)
            validate_mapgen_method(path, objects)
            validate_mapgen_update_effects(path, objects)
            validate_furniture_required_fields(path, objects)
            validate_recipe_activity_level(path, objects)
            validate_monster_attacks(path, objects)
            validate_math_actor_scopes(path, objects)
            validate_dynamic_lines(path, objects)
            validate_turn_cost_durations(path, objects)
            validate_query_defaults(path, objects)
            validate_location_target_params(path, objects)
            validate_om_location_conditions(path, objects)
            validate_known_loot_migrations(path, objects)
            if sum(entry.get("type") == "mod_tileset" for entry in objects) > 1:
                raise ValidationError(
                    f"{path.relative_to(ROOT)}: CDDA 0.I-1 requires one mod_tileset per file"
                )
            package_objects[path] = objects
            json_count += 1
        validate_early_map_ids(package_objects)
        validate_delayed_eocs(package_objects)
        objects_by_package[package] = package_objects

    packages_by_id: dict[str, Path] = {}
    for package, objects_by_file in objects_by_package.items():
        mod_id = validate_modinfo(package, objects_by_file)
        if mod_id in packages_by_id:
            raise ValidationError(
                f"duplicate MOD_INFO id {mod_id!r}: {packages_by_id[mod_id]} and {package}"
            )
        packages_by_id[mod_id] = package
    if set(packages_by_id) != {CONTENT_MOD_ID, GRAPHICS_MOD_ID}:
        raise ValidationError(
            f"expected mod IDs {CONTENT_MOD_ID!r} and {GRAPHICS_MOD_ID!r}; found {sorted(packages_by_id)}"
        )

    catalog_count = sum(validate_translation_catalogs(package) for package in packages)

    content_package = packages_by_id[CONTENT_MOD_ID]
    known_ids: set[str] = set()
    id_locations: dict[tuple[str, str], list[Path]] = defaultdict(list)
    for path, objects in objects_by_package[content_package].items():
        for entry in objects:
            object_type = entry.get("type")
            object_id = entry.get("id")
            if object_type != "mod_tileset" and isinstance(object_id, str):
                known_ids.add(object_id)
                if isinstance(object_type, str):
                    id_locations[(object_type, object_id)].append(path)
    duplicates = {
        key: locations for key, locations in id_locations.items() if len(locations) > 1
    }
    if duplicates:
        details = "; ".join(
            f"{object_type} {object_id!r} in {', '.join(str(p.relative_to(ROOT)) for p in paths)}"
            for (object_type, object_id), paths in sorted(duplicates.items())
        )
        raise ValidationError(f"duplicate typed object IDs: {details}")

    # CDDA 0.I-1 does not finalize deferred profession definitions. A mod-local
    # copy-from must be loaded after its base profession or the ID disappears.
    local_professions = {
        object_id for (object_type, object_id) in id_locations if object_type == "profession"
    }
    loaded_professions: set[str] = set()
    for path, objects in objects_by_package[content_package].items():
        for entry in objects:
            if entry.get("type") != "profession":
                continue
            parent = entry.get("copy-from")
            if parent in local_professions and parent not in loaded_professions:
                raise ValidationError(
                    f"{path.relative_to(ROOT)}: profession {entry.get('id')!r} "
                    f"copies {parent!r} before the base is loaded"
                )
            if isinstance(entry.get("id"), str):
                loaded_professions.add(entry["id"])

    expected_extra = load_expected_extra_compatibility()
    sheet_count = 0
    tile_count = 0
    tileset_count = 0
    for package, objects_by_file in objects_by_package.items():
        mod_id = next(key for key, value in packages_by_id.items() if value == package)
        expected = BASE_TILESET_IDS if mod_id == CONTENT_MOD_ID else expected_extra
        authored_policy = read_json(ROOT / 'tools/fixtures/authored-common-sprites-2026-10-25.json')
        authored_defs = {x['definition'] for x in authored_policy['sheets']}
        bound_images: set[Path] = set()
        overmap_bindings = {}
        if mod_id == CONTENT_MOD_ID:
            terrain_ids = {
                obj["id"] for objects in objects_by_file.values() for obj in objects
                if obj.get("type") == "overmap_terrain"
            }
        for path, objects in objects_by_file.items():
            for entry in objects:
                if entry.get("type") == "mod_tileset":
                    compatibility = expected
                    if mod_id == CONTENT_MOD_ID and path.name in authored_defs:
                        compatibility = authored_policy["compatibility"]
                    overmap = OVERMAP_TILESETS.get(path.name) if mod_id == CONTENT_MOD_ID else None
                    if overmap:
                        compatibility = [overmap[0]]
                    sheets, tiles = validate_tileset(package, path, entry, compatibility, known_ids)
                    if overmap:
                        overmap_bindings[path.name] = validate_overmap_sheet(
                            path, entry["tiles-new"], overmap[1], terrain_ids
                        )
                    bound_images.update((package / sheet["file"]).resolve() for sheet in entry["tiles-new"])
                    tileset_count += 1
                    sheet_count += sheets
                    tile_count += tiles
        if mod_id == CONTENT_MOD_ID:
            if overmap_bindings.keys() != OVERMAP_TILESETS.keys():
                raise ValidationError("Missing overmap tileset definition")
            first = next(iter(overmap_bindings.values()))
            if any(mapping != first for mapping in overmap_bindings.values()):
                raise ValidationError("Overmap tilesets must use identical sprite indices")
        unbound = sorted(p.relative_to(package).as_posix() for p in package.rglob("*.png")
                         if p.resolve() not in bound_images)
        if unbound:
            raise ValidationError(f"{mod_id}: unbound PNG files: {', '.join(unbound)}")

    return {
        "packages": len(packages),
        "translation_catalogs": catalog_count,
        "json_files": json_count,
        "tileset_definitions": tileset_count,
        "sprite_sheets": sheet_count,
        "tile_ids": tile_count,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=ROOT,
        help="repository root (defaults to the parent of tools/)",
    )
    args = parser.parse_args()
    try:
        counts = validate_repository(args.root)
    except ValidationError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print(
        "OK: {packages} packages, {json_files} JSON files, "
        "{tileset_definitions} mod_tileset definitions, {sprite_sheets} sprite sheets, "
        "{tile_ids} tile IDs, {translation_catalogs} translation catalogs".format(**counts)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
