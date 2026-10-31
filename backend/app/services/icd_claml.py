import re
import xml.etree.ElementTree as ET


def _text(label) -> str:
    return re.sub(r"\s+", " ", "".join(label.itertext())).strip()


def _rubrics(el) -> dict:
    out = {}
    for r in el.findall("Rubric"):
        lab = r.find("Label")
        if lab is not None:
            out.setdefault(r.get("kind"), []).append(_text(lab))
    return out


def parse_claml(path: str):
    classes, modifiers, mod_classes = {}, {}, {}
    for _, el in ET.iterparse(path, events=("end",)):
        if el.tag == "Class":
            rub = _rubrics(el)
            sup = el.find("SuperClass")
            classes[el.get("code")] = {
                "code": el.get("code"), "kind": el.get("kind"),
                "display": (rub.get("preferred") or [""])[0],
                "parent": sup.get("code") if sup is not None else None,
                "modified_by": [m.get("code") for m in el.findall("ModifiedBy")],
                "excluded": [m.get("code") for m in el.findall("ExcludeModifier")],
                "has_sub": el.find("SubClass") is not None,
            }
            el.clear()
        elif el.tag == "Modifier":
            modifiers[el.get("code")] = [s.get("code") for s in el.findall("SubClass")]
            el.clear()
        elif el.tag == "ModifierClass":
            mod_classes[(el.get("modifier"), el.get("code"))] = (
                _rubrics(el).get("preferred") or [""])[0]
            el.clear()
    return classes, modifiers, mod_classes


# Generate codes that exist only through modifiers (E11.9 = E11 + '.9')
def expand(classes, modifiers, mod_classes) -> dict:
    out = {}
    for c in classes.values():
        for mod in c["modified_by"]:
            if mod in c["excluded"]:
                continue
            for sub in modifiers.get(mod, []):
                label = mod_classes.get((mod, sub))
                code = c["code"] + sub
                if not label or code in classes or code in out:
                    continue
                if "." not in code and len(code) > 3:       # not a valid code shape
                    continue
                out[code] = {"code": code, "kind": "category", "parent": c["code"],
                             "display": f"{c['display']}, {label}", "has_sub": False}
    return out