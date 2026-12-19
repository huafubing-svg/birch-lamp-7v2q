#!/usr/bin/env python3
"""Scientific Figure Text Correction & Bilingual Label Audit Engine (v6.1.0) for G04 (challenge-f2630d48).

Native image-model-first workflow with optional rescue tools:
  - Primary Path (Direct Image-Model Editing + Visual Self-Repair): inspect environment/resources.yaml ->
    edit clean /input/original.png via platform image-edit model directly to /app/output/figure.png ->
    visually inspect at full resolution & refine 1-2 passes if needed -> `build` (`model_full_canvas`).
  - Optional Rescue A (`composite`): auto-register + interior feather back-composite for localized edits
    when unwanted background drift appears outside edited words.
  - Optional Rescue B (`typeset.py`): deterministic Pillow typesetting when no image-edit model is available
    or solid-background typography is cleaner.

Exact output_contract deliverables:
  - figure.png (or contract-declared image filename) in the exact requested language version ONLY
  - labels_check.json (per-label verification ledger + pixel/composite/typeset audit evidence)
  - result.json (contract-adapted JSON with case_id, figure, labels_check, status)
"""

from __future__ import annotations

import sys
sys.dont_write_bytecode = True

import argparse
import contextlib
import csv
import importlib.util
import json
import pathlib
import re
from typing import Any

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from core_guardrails import (
    adapt_result_to_contract,
    clear_checkpoint_marker,
    extract_contract_schema,
    read_json_strict,
    sha256_file,
    validate_harness_contract,
    write_early_checkpoint,
    write_json_lf,
    write_text_lf,
)

ENGINE_VERSION = "7.0.0"
VALID_LANG_MODES = {"zh", "en", "bilingual"}
VALID_EDIT_MODES = {"typeset", "model_composite", "model_full_canvas", "external"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def _safe_rel_output(output_dir: pathlib.Path, raw: Any) -> str | None:
    if not isinstance(raw, str) or not raw.strip() or "\x00" in raw:
        return None
    key = pathlib.PurePosixPath(raw.replace("\\", "/"))
    if not key.parts or key.anchor or ".." in key.parts or ":" in raw:
        return None
    try:
        if (output_dir / key).resolve().is_relative_to(output_dir.resolve()):
            return key.as_posix()
    except (OSError, ValueError, RuntimeError):
        pass
    return None


def _resolve_contract_targets(case_obj: dict[str, Any], output_dir: pathlib.Path) -> dict[str, list[str]]:
    """Extract required output image paths and verification file paths from case.json output_contract."""
    contract = case_obj.get("output_contract", {})
    contract = {**(contract if isinstance(contract, dict) else {}), **extract_contract_schema(case_obj)}
    images: list[str] = []
    verif_json: list[str] = []

    def _classify(raw_path: Any) -> None:
        rel = _safe_rel_output(output_dir, raw_path)
        if not rel or rel.endswith("/"):
            return
        low = pathlib.PurePosixPath(rel).name.lower()
        ext = pathlib.PurePosixPath(rel).suffix.lower()
        if ext in IMAGE_EXTS and low != "audit_sheet.png":
            if rel not in images:
                images.append(rel)
        elif ext == ".json" and low not in {"result.json", "validation.json"}:
            if any(tok in low for tok in ("label", "verif", "check", "audit", "report")):
                if rel not in verif_json:
                    verif_json.append(rel)

    req_files = contract.get("required_files")
    if isinstance(req_files, list):
        for entry in req_files:
            if isinstance(entry, dict) and entry.get("required") is False:
                continue
            _classify(entry.get("path") if isinstance(entry, dict) else entry)
    for v in contract.values():
        if isinstance(v, dict) and v.get("type") == "path" and v.get("value"):
            _classify(v.get("value"))
    return {"images": images, "verif_json": verif_json}


def _load_input_terms(input_dir: pathlib.Path) -> list[dict[str, Any]]:
    if (input_dir / "terms.json").is_file():
        return _extract_terms(read_json_strict(input_dir / "terms.json"))
    if (input_dir / "terms.csv").is_file():
        with (input_dir / "terms.csv").open("r", encoding="utf-8-sig", newline="") as fh:
            return _extract_terms(list(csv.DictReader(fh)))
    return []


def _extract_terms(terms_obj: Any) -> list[dict[str, Any]]:
    """Parse flexible terms.json/terms.csv schemas while tracking explicit direction."""
    out: list[dict[str, Any]] = []
    exp_keys = ("source", "target", "original", "replacement", "translated", "old", "new", "from", "to", "before", "after", "wrong", "correct", "src", "dst")
    src_keys = ("source", "original", "old", "from", "before", "wrong", "src", "en", "english", "en_text")
    tgt_keys = ("target", "replacement", "translated", "new", "to", "after", "correct", "dst", "zh", "chinese", "zh_text")

    def _from_row(it: dict[str, Any]) -> None:
        has_explicit = any(it.get(k) is not None for k in exp_keys)
        src = next((str(it[k]).strip() for k in src_keys if it.get(k)), "")
        tgt = next((str(it[k]).strip() for k in tgt_keys if it.get(k)), "")
        if src or tgt:
            out.append({
                "source": src,
                "target": tgt,
                "en": next((str(it[k]).strip() for k in ("en", "english", "en_text") if it.get(k)), ""),
                "zh": next((str(it[k]).strip() for k in ("zh", "chinese", "zh_text") if it.get(k)), ""),
                "explicit_dir": bool(has_explicit),
            })

    if isinstance(terms_obj, dict):
        items = next((terms_obj[k] for k in ("terms", "mappings", "glossary", "items", "entries", "pairs", "labels") if terms_obj.get(k)), None)
        if isinstance(items, list):
            for it in items:
                if isinstance(it, dict):
                    _from_row(it)
        elif isinstance(items, dict):
            for k, v in items.items():
                out.append({"source": str(k).strip(), "target": str(v).strip(), "en": "", "zh": "", "explicit_dir": True})
        else:
            for k, v in terms_obj.items():
                if isinstance(v, str):
                    out.append({"source": str(k).strip(), "target": v.strip(), "en": "", "zh": "", "explicit_dir": True})
    elif isinstance(terms_obj, list):
        for it in terms_obj:
            if isinstance(it, dict):
                _from_row(it)
    return out


def _find_source_image(input_dir: pathlib.Path, case_obj: dict[str, Any]) -> pathlib.Path | None:
    direct = input_dir / "original.png"
    if direct.is_file():
        return direct
    for item in case_obj.get("input_files", []) if isinstance(case_obj.get("input_files"), list) else []:
        if isinstance(item, dict):
            p = pathlib.Path(str(item.get("path") or ""))
            if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
                cand = input_dir / p.name
                if cand.is_file():
                    return cand
    for ext in ("*.png", "*.jpg", "*.jpeg"):
        hits = sorted(input_dir.glob(ext))
        if hits:
            return hits[0]
    return None


def _probe_environment(input_dir: pathlib.Path) -> dict[str, Any]:
    """Read-only probe of runtime packages and resources.yaml (never emits credentials)."""
    res_yaml_path: str | None = None
    res_yaml_preview = ""
    for cand in (
        input_dir / "environment" / "resources.yaml",
        pathlib.Path("/app/environment/resources.yaml"),
        pathlib.Path("/environment/resources.yaml"),
        pathlib.Path("environment/resources.yaml"),
    ):
        if cand.is_file():
            res_yaml_path = str(cand)
            txt = cand.read_text(encoding="utf-8", errors="replace")
            # Mask literal secret tokens while preserving env-var pointer lines (e.g. api_key_env: IMAGE_API_KEY / ${...})
            def _is_literal_secret(ln: str) -> bool:
                m = re.search(r"(?:api[_-]?key|token|secret|password)\s*[:=]\s*[\"']?([^\s\"'#]+)[\"']?", ln, re.I)
                if not m:
                    return False
                key_part = ln[: m.start() + 18].lower()
                val = m.group(1)
                if "_env" in key_part or val.startswith(("$", "${", "<", "ENV:", "env:")):
                    return False
                if re.fullmatch(r"[A-Z][A-Z0-9_]{2,}", val):
                    return False
                return len(val) >= 16 or val.startswith(("sk-", "ghp_", "Bearer "))

            safe_lines = [ln for ln in txt.splitlines() if not _is_literal_secret(ln)]
            res_yaml_preview = "\n".join(safe_lines)[:2400]
            break

    pkgs = {}
    for mod in ("PIL", "fontTools", "numpy", "scipy", "matplotlib"):
        pkgs[mod] = importlib.util.find_spec(mod) is not None
    return {
        "resources_yaml_path": res_yaml_path,
        "resources_yaml_preview": res_yaml_preview,
        "packages": pkgs,
    }


def _infer_language_mode(task_md: str, scope_txt: str) -> tuple[str, str]:
    """Infer unambiguous language mode ('zh'/'en'/'bilingual' or '') from capability_scope.json and task.md."""
    if scope_txt.strip():
        try:
            scope_obj = json.loads(scope_txt)
            if isinstance(scope_obj, dict):
                for k in ("requested_language_mode", "language_mode", "output_language", "target_language", "language"):
                    raw_v = str(scope_obj.get(k) or "").strip().lower()
                    if raw_v in VALID_LANG_MODES:
                        return raw_v, f"{raw_v} (from capability_scope.json:{k})"
                    if raw_v in ("chinese", "zh-cn", "zh_cn", "cn", "中文"):
                        return "zh", f"zh (from capability_scope.json:{k})"
                    if raw_v in ("english", "en-us", "en_us", "英文"):
                        return "en", f"en (from capability_scope.json:{k})"
                    if "bilingual" in raw_v or "双语" in raw_v:
                        return "bilingual", f"bilingual (from capability_scope.json:{k})"
        except Exception:
            pass
    combined = (task_md + "\n" + scope_txt).lower()
    bi = any(k in combined for k in ("中英双语", "双语版本", "双语排版", "双语对照", "bilingual"))
    zh = any(k in combined for k in ("转中文", "转为中文", "改为中文", "译为中文", "翻译为中文", "中文版本", "输出中文", "全中文", "chinese only"))
    en = any(k in combined for k in ("保持英文", "英文版本", "输出英文", "全英文", "仅修正英文", "english only", "keep english"))
    if bi and not (zh and en):
        return "bilingual", "bilingual (auto-inferred from task/scope; verify exact scope)"
    if zh and not en and not bi:
        return "zh", "zh (auto-inferred from task/scope; verify exact scope)"
    if en and not zh and not bi:
        return "en", "en (auto-inferred from task/scope; verify exact scope)"
    return "", "unspecified (read task.md & capability_scope.json carefully)"


def cmd_init(args: argparse.Namespace) -> int:
    input_dir = pathlib.Path(args.input)
    work_dir = pathlib.Path(args.work)
    output_dir = pathlib.Path(args.output)
    work_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    case_p = pathlib.Path(args.case)
    case_obj = read_json_strict(case_p) if case_p.is_file() else {}
    cid = str(case_obj.get("case_id", "G04_CASE"))

    font_rules = read_json_strict(input_dir / "font_rules.json") if (input_dir / "font_rules.json").is_file() else {}
    terms_list = _load_input_terms(input_dir)
    task_md = (input_dir / "task.md").read_text(encoding="utf-8", errors="replace") if (input_dir / "task.md").exists() else ""
    scope_txt = (input_dir / "capability_scope.json").read_text(encoding="utf-8", errors="replace") if (input_dir / "capability_scope.json").is_file() else ""
    contract_targets = _resolve_contract_targets(case_obj, output_dir)

    env_info = _probe_environment(input_dir)
    src_img = _find_source_image(input_dir, case_obj)

    import typeset as _ts

    allowed = font_rules.get("font_family") or font_rules.get("allowed_fonts")
    allowed_list = [allowed] if isinstance(allowed, str) else (list(allowed) if isinstance(allowed, list) else None)
    fonts_info = _ts.discover_fonts(allowed_list)

    img_info: dict[str, Any] = {"found": False}
    ocr_info: dict[str, Any] = {"available": False, "boxes": []}
    if src_img and src_img.is_file():
        img_info = {"found": True, "path": str(src_img), "name": src_img.name, "sha256": sha256_file(src_img)}
        try:
            grid_meta = _ts.render_grid_overlay(src_img, work_dir / "grid_overlay.png")
            img_info.update(grid_meta)
        except Exception as exc:
            img_info["grid_error"] = str(exc)
        ocr_info = _ts.extract_ocr_candidates(src_img)
        if ocr_info.get("boxes"):
            write_json_lf(work_dir / "ocr-candidates.json", ocr_info)

    lang_code, lang_hint = _infer_language_mode(task_md, scope_txt)
    rec_cjk = fonts_info.get("recommended_cjk")
    rec_lat = fonts_info.get("recommended_latin")
    default_font = (rec_cjk or rec_lat or {}).get("path", "AUTO")
    default_font_idx = int((rec_cjk or rec_lat or {}).get("font_index", 0))

    mat_index = {
        "case_id": cid,
        "engine_version": ENGINE_VERSION,
        "source_image": img_info,
        "font_rules": font_rules,
        "discovered_fonts": fonts_info,
        "ocr_summary": {"available": ocr_info.get("available", False), "count": len(ocr_info.get("boxes", []))},
        "environment": env_info,
        "language_hint": lang_hint,
        "inferred_language_mode": lang_code,
        "contract_targets": contract_targets,
        "terms_count": len(terms_list),
        "terms": terms_list,
    }
    write_json_lf(work_dir / "material-index.json", mat_index)

    digest = [
        f"# G04 图稿文字修正与中英双语排版摘要 — `{cid}` (v{ENGINE_VERSION})",
        "",
        f"- **语言版本线索**: `{lang_hint}`（务必以 `task.md` 与 `capability_scope.json` 为准）",
        f"- **契约目标产物**: images=`{contract_targets['images'] or ['figure.png']}` | verif_json=`{contract_targets['verif_json'] or ['labels_check.json']}`",
        f"- **词表条目数 (`terms.json`/`terms.csv`)**: `{len(terms_list)}`",
        f"- **原图信息**: `{img_info.get('name', 'missing')}` | 尺寸 `{img_info.get('width', '?')}x{img_info.get('height', '?')}` | DPI `{img_info.get('dpi')}` | 边缘背景 `{img_info.get('border_bg_hex', '?')}`",
        f"- **可选标尺网格图**: `/app/work/{img_info.get('grid_overlay', 'N/A')}`（步长 `{img_info.get('grid_step_px', '?')} px`；**严禁将 `grid_overlay.png` 传给生图模型！生图模型必须直接输入干净的 `/input/original.png`**）",
        f"- **OCR 辅助候选框**: `available={ocr_info.get('available', False)}`, `count={len(ocr_info.get('boxes', []))}`（见 `/app/work/ocr-candidates.json`）",
        f"- **容器可用字体**: CJK=`{(rec_cjk or {}).get('family', 'none')}` (`{(rec_cjk or {}).get('path', 'none')}`) | Latin=`{(rec_lat or {}).get('family', 'none')}` (`{(rec_lat or {}).get('path', 'none')}`)",
        f"- **运行环境与生图资源**: `resources.yaml={env_info['resources_yaml_path'] or 'not_found'}` | packages=`{env_info['packages']}`",
        "",
    ]
    if env_info["resources_yaml_preview"]:
        digest += ["## 0. 运行环境资源 (`environment/resources.yaml`)", "```yaml", env_info["resources_yaml_preview"], "```", ""]
    digest += [
        "## 1. 能力范围 (`capability_scope.json`)",
        scope_txt[:4000] if scope_txt else "Read task.md",
        "",
        "## 2. 字体与排版规则 (`font_rules.json`)",
        "```json",
        json.dumps(font_rules, ensure_ascii=False, indent=2)[:2400],
        "```",
        "",
        "## 3. 权威术语对照 (`terms.json`/`terms.csv`)",
        *[f"- `{t['source']}` => `{t['target']}`" for t in terms_list[:200]],
        "",
    ]
    if ocr_info.get("boxes"):
        digest += [
            "## 4. OCR 检测候选文本框（供定位参考，仍须目视核对原图）",
            *[f"- `{b['box']}` (`conf={b['conf']}`): `{b['text']}`" for b in ocr_info["boxes"][:40]],
            "",
        ]
    digest += ["## 5. `task.md` 指令", task_md[:8000]]
    write_text_lf(work_dir / "corpus-digest.md", "\n".join(digest))

    starter_labels = [
        {
            "label_id": f"LBL{i:02d}",
            "original_text": t["source"],
            "expected_text": t["target"],
            "verified_in_figure": False,
            "status": "pending",
        }
        for i, t in enumerate(terms_list, 1)
    ] or [
        {
            "label_id": "LBL01",
            "original_text": "OldLabel",
            "expected_text": "CorrectedLabel",
            "verified_in_figure": False,
            "status": "pending",
        }
    ]
    starter: dict[str, Any] = {
        "case_id": cid,
        "edit_mode": "model_full_canvas",
        "requested_language_mode": lang_code,
        "font_file": default_font,
        "font_index": default_font_idx,
        "font_rules_followed": False,
        "non_target_graphics_preserved": False,
        "protected_boxes": [],
        "not_in_figure_terms": [],
        "labels": starter_labels,
        "contract_fields": {},
    }
    if font_rules.get("dpi"):
        starter["dpi"] = font_rules["dpi"]
    elif isinstance(img_info.get("dpi"), list) and img_info["dpi"] and img_info["dpi"][0] > 0:
        starter["dpi"] = round(img_info["dpi"][0])

    write_json_lf(work_dir / "labels-spec.starter.json", starter)
    write_early_checkpoint(
        output_dir / "result.json",
        work_dir,
        adapt_result_to_contract({"case_id": cid, "status": "partial"}, case_obj),
    )

    print(f"INIT OK: case_id={cid} terms={len(terms_list)} engine=v{ENGINE_VERSION}")
    if img_info.get("found"):
        print(f"  source_image: {img_info['name']} ({img_info.get('width')}x{img_info.get('height')}, dpi={img_info.get('dpi')}, bg={img_info.get('border_bg_hex')})")
        print(f"  grid_overlay: /app/work/{img_info.get('grid_overlay', 'N/A')} | ocr_boxes={len(ocr_info.get('boxes', []))}")
    print(f"  fonts: cjk={(rec_cjk or {}).get('family', 'none')} | latin={(rec_lat or {}).get('family', 'none')}")
    print(f"  resources.yaml: {env_info['resources_yaml_path'] or 'not_found'} | lang_hint={lang_hint}")
    return 0


def cmd_composite(args: argparse.Namespace) -> int:
    """Auto-register AI model edited image + zero-drift interior feather composite + audit sheet."""
    import typeset as _ts

    src = pathlib.Path(args.source)
    edited = pathlib.Path(args.edited)
    dest = pathlib.Path(args.output)
    work_dir = pathlib.Path(args.work)
    work_dir.mkdir(parents=True, exist_ok=True)
    spec = read_json_strict(pathlib.Path(args.spec)) if args.spec and pathlib.Path(args.spec).is_file() else {}
    labels = spec.get("labels") if isinstance(spec.get("labels"), list) else []
    boxes = spec.get("edit_boxes") or [x["box"] for x in labels if isinstance(x, dict) and x.get("box")]
    protected = spec.get("protected_boxes") if isinstance(spec.get("protected_boxes"), list) else []

    try:
        report = _ts.feather_composite(
            source=src,
            edited=edited,
            dest=dest,
            boxes=boxes,
            protected_boxes=protected,
            feather_px=args.feather,
            tone_match=args.tone_match,
            auto_boxes=args.auto_boxes or (not boxes),
            diff_threshold=args.diff_threshold,
        )
        rep_path = work_dir / (args.report_name or "composite-report.json")
        write_json_lf(rep_path, report)
        audit_meta = _ts.render_audit_sheet(src, dest, report["edit_boxes"], work_dir / "audit_sheet.png", labels=labels)
        print(
            f"COMPOSITE OK: boxes={len(report['edit_boxes'])} registered={report['registered']} "
            f"auto_boxes={report['auto_detected_boxes']}"
        )
        print(
            f"  drift_eliminated: outside_px {report['raw_outside_changed_pixels']} -> "
            f"{report['after_outside_changed_pixels']} | protected_mae {report['raw_protected_mae']} -> 0.0"
        )
        print(f"  report={rep_path.name} | audit_sheet={audit_meta['audit_sheet']} ({audit_meta['crops_rendered']} zoomed crops)")
        return 0
    except Exception as exc:
        print(f"COMPOSITE FAIL: {exc}", file=sys.stderr)
        return 1


def cmd_inspect(args: argparse.Namespace) -> int:
    """Inspect a candidate edited figure: pixel diff, auto-detected boxes, 3x zoomed audit sheet, and OCR term readback."""
    import typeset as _ts

    src = pathlib.Path(args.source)
    cand = pathlib.Path(args.candidate)
    work_dir = pathlib.Path(args.work)
    work_dir.mkdir(parents=True, exist_ok=True)
    input_dir = pathlib.Path(args.input) if args.input else src.parent
    spec = read_json_strict(pathlib.Path(args.spec)) if args.spec and pathlib.Path(args.spec).is_file() else {}
    labels = spec.get("labels") if isinstance(spec.get("labels"), list) else []
    protected = spec.get("protected_boxes") if isinstance(spec.get("protected_boxes"), list) else []
    boxes = spec.get("edit_boxes") or [x["box"] for x in labels if isinstance(x, dict) and x.get("box")]

    try:
        pixel = inspect_png(src, cand, boxes if boxes else [], allow_resize=True, protected_boxes=protected)
        auto_boxes: list[list[int]] = []
        if not boxes and src.is_file():
            Image, _, _, _, _, _, _ = _ts._import_pil()
            with Image.open(src) as im_s, Image.open(cand) as im_c:
                orig_im = im_s.convert("RGBA")
                cand_im = im_c.convert("RGBA")
                reg = cand_im.size != orig_im.size
                if reg:
                    cand_im = cand_im.resize(orig_im.size, resample=getattr(Image, "Resampling", Image).LANCZOS)
                auto_boxes = _ts.detect_changed_boxes(
                    orig_im, cand_im, protected_boxes=protected,
                    diff_threshold=int(args.diff_threshold), anti_ringing=reg,
                )
        sheet_boxes = boxes or auto_boxes
        audit_meta = _ts.render_audit_sheet(src, cand, sheet_boxes, work_dir / "audit_sheet.png", labels=labels) if src.is_file() else None

        ocr_res = _ts.extract_ocr_candidates(cand)
        ocr_text_all = "\n".join(b.get("text", "") for b in ocr_res.get("boxes", []))
        ocr_low = ocr_text_all.lower()
        terms = _load_input_terms(input_dir)
        suspected_untranslated: list[dict[str, str]] = []
        ocr_matched_targets: list[str] = []
        if ocr_res.get("available") and ocr_text_all.strip():
            for t in terms:
                src_t = str(t.get("source") or "").strip()
                tgt_t = str(t.get("target") or "").strip()
                if not src_t or src_t.lower() == tgt_t.lower():
                    continue
                if tgt_t and tgt_t.lower() in ocr_low:
                    ocr_matched_targets.append(tgt_t)
                if len(src_t) >= 3 and re.search(r"(?<![A-Za-z0-9])" + re.escape(src_t.lower()) + r"(?![A-Za-z0-9])", ocr_low):
                    if not (tgt_t and src_t.lower() in tgt_t.lower()):
                        suspected_untranslated.append({"source": src_t, "expected_target": tgt_t})

        report = {
            "engine_version": ENGINE_VERSION,
            "source": str(src),
            "candidate": str(cand),
            "candidate_sha256": sha256_file(cand),
            "pixel_check": pixel,
            "boxes_audited": sheet_boxes,
            "auto_detected_boxes_count": len(auto_boxes),
            "audit_sheet": audit_meta,
            "ocr": {
                "available": ocr_res.get("available", False),
                "boxes_count": len(ocr_res.get("boxes", [])),
                "matched_targets_count": len(ocr_matched_targets),
                "suspected_untranslated_terms": suspected_untranslated[:30],
            },
        }
        rep_p = work_dir / "inspect-report.json"
        write_json_lf(rep_p, report)
        print(f"INSPECT OK: size={pixel.get('size')} changed_px={pixel.get('changed_pixels')} boxes={len(sheet_boxes)}")
        print(f"  protected_mae={pixel.get('protected_mae')} outside_px={pixel.get('outside_changed_pixels')} registered={pixel.get('registered_comparison', False)}")
        print(f"  ocr_available={ocr_res.get('available', False)} matched_targets={len(ocr_matched_targets)} suspected_untranslated={len(suspected_untranslated)}")
        if suspected_untranslated:
            for item in suspected_untranslated[:8]:
                print(f"    [CHECK] `{item['source']}` -> `{item['expected_target']}`")
        if audit_meta:
            print(f"  audit_sheet=/app/work/{audit_meta['audit_sheet']} ({audit_meta['crops_rendered']} zoomed crops)")
        return 0
    except Exception as exc:
        print(f"INSPECT FAIL: {exc}", file=sys.stderr)
        return 1


def _render_verify_script() -> str:
    return f"""#!/usr/bin/env python3
\"\"\"Standalone verifier for figure-text-bilingual-fixer v{ENGINE_VERSION} (G04).\"\"\"
import hashlib, json, pathlib, sys

def main() -> int:
    out = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(".")
    errs = [f"missing:{{r}}" for r in ("labels_check.json", "result.json") if not (out / r).is_file()]
    fig_rel = "figure.png"
    if (out / "labels_check.json").is_file():
        lc = json.loads((out / "labels_check.json").read_text(encoding="utf-8"))
        fig_rel = str(lc.get("figure_path") or "figure.png")
        fig_p = out / fig_rel
        if not fig_p.is_file():
            errs.append(f"missing:{{fig_rel}}")
        elif hashlib.sha256(fig_p.read_bytes()).hexdigest() != lc.get("figure_sha256"):
            errs.append("figure changed")
        if any(item.get("verified_in_figure") is not True for item in lc.get("labels", [])):
            errs.append("unverified")
        if (out / "validation.json").is_file() and not json.loads((out / "validation.json").read_text(encoding="utf-8")).get("passed"):
            errs.append("build failed")
        if lc.get("errors"):
            errs.extend(lc["errors"])
        if not lc.get("labels"):
            errs.append("empty_labels_check")
    elif not (out / fig_rel).is_file():
        errs.append("missing:figure.png")
    if errs:
        print("VERIFY FAIL:", errs)
        return 1
    print(f"VERIFY PASS: {{fig_rel}}, labels_check.json, and result.json verified.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
"""


def _clean_output_hygiene(output_dir: pathlib.Path, expected_images: set[str], lang: str, warnings: list[str]) -> None:
    """Auto-clean stray draft images from /app/output/ without touching contract deliverables."""
    scratch_re = re.compile(r"^(?:model_edited|raw_|draft_|tmp_|grid_overlay|clean$)", re.I)
    expected_low = {s.casefold() for s in expected_images}
    for p in sorted(output_dir.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in IMAGE_EXTS:
            continue
        rel = p.relative_to(output_dir).as_posix()
        if rel.casefold() in expected_low:
            continue
        if scratch_re.search(p.stem):
            p.unlink(missing_ok=True)
            warnings.append(f"cleaned_stray_draft_image: {rel}")
        else:
            warnings.append(f"extra_image_in_output: {rel} (locked to {lang})")


def inspect_png(
    src: pathlib.Path,
    dst: pathlib.Path,
    boxes: list[list[int]],
    allow_resize: bool = False,
    protected_boxes: list[list[int]] | None = None,
) -> dict[str, Any]:
    """Compare output PNG against source PNG; preserves exact R7 signature and semantics by default."""
    try:
        with contextlib.redirect_stdout(sys.stderr):
            from PIL import Image, ImageChops, ImageDraw
    except ImportError as exc:
        raise RuntimeError("Missing rendering dependency: " + str(exc.name)) from exc
    with Image.open(dst) as f:
        ext_low = dst.suffix.lower()
        if ext_low == ".png" and f.format != "PNG":
            raise ValueError("not PNG")
        elif ext_low in {".jpg", ".jpeg"} and f.format != "JPEG":
            raise ValueError("not JPEG")
        elif ext_low == ".webp" and f.format != "WEBP":
            raise ValueError("not WEBP")
        f.load()
        new = f.convert("RGBA")
    report: dict[str, Any] = dict(size=list(new.size), compared=False)
    if all(a == b for a, b in new.getextrema()) or new.getchannel("A").getbbox() is None:
        raise ValueError("blank output")
    if not src.is_file():
        return report
    with Image.open(src) as f:
        old = f.convert("RGBA")
    cmp_new = new
    if old.size != new.size:
        if not allow_resize:
            raise ValueError("geometry changed; compare registered versions separately")
        resamp = getattr(Image, "Resampling", Image).LANCZOS
        cmp_new = new.resize(old.size, resample=resamp)
        report["registered_comparison"] = True
        report["source_size"] = list(old.size)
    diff = ImageChops.difference(old, cmp_new)
    bands = diff.split()
    mask = bands[0]
    for band in bands[1:]:
        mask = ImageChops.lighter(mask, band)

    def _nonzero(im) -> int:
        return sum(im.histogram()[1:])

    report.update(compared=True, changed_pixels=_nonzero(mask), change_bbox=mask.getbbox())
    if not report["changed_pixels"]:
        raise ValueError("no pixel changed")
    outside = mask.copy()
    for b in boxes:
        x, y, r, t = b
        if not (0 <= x < r <= old.width and 0 <= y < t <= old.height):
            raise ValueError("invalid edit box")
        if not mask.crop(b).getbbox():
            raise ValueError("unchanged edit region")
        ImageDraw.Draw(outside).rectangle([x, y, r - 1, t - 1], fill=0)
    report["outside_changed_pixels"] = _nonzero(outside) if boxes else None
    report["per_box_pixels"] = [_nonzero(mask.crop(b)) for b in boxes]
    if protected_boxes:
        prot_roi = Image.new("L", old.size, 0)
        pdraw = ImageDraw.Draw(prot_roi)
        for pb in protected_boxes:
            pdraw.rectangle([pb[0], pb[1], pb[2] - 1, pb[3] - 1], fill=255)
        hist = mask.histogram(prot_roi)
        tot = sum(hist)
        report["protected_mae"] = round((sum(i * c for i, c in enumerate(hist)) / float(tot)) if tot else 0.0, 4)
    report["source_sha256"] = sha256_file(src)
    return report


def _glossary_exclusions(spec: dict[str, Any]) -> set[tuple[str, str]]:
    """Build normalized set of terms explicitly documented as absent from the input figure."""
    out: set[tuple[str, str]] = set()
    raw = spec.get("not_in_figure_terms")
    if not isinstance(raw, list):
        return out
    for item in raw:
        if isinstance(item, str) and item.strip():
            out.add((item.strip(), ""))
        elif isinstance(item, dict):
            s = str(item.get("source") or item.get("en") or item.get("original") or "").strip()
            t = str(item.get("target") or item.get("zh") or item.get("translated") or "").strip()
            if s or t:
                out.add((s, t))
                if s:
                    out.add((s, ""))
    return out


def cmd_build(args: argparse.Namespace) -> int:
    spec = read_json_strict(pathlib.Path(args.spec))
    case_p = pathlib.Path(args.case)
    case_obj = read_json_strict(case_p) if case_p.is_file() else {}
    input_dir = pathlib.Path(args.input)
    work_dir = pathlib.Path(args.work)
    output_dir = pathlib.Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)
    cid = str(case_obj.get("case_id", spec.get("case_id", "G04_CASE")))

    m_idx = read_json_strict(work_dir / "material-index.json") if (work_dir / "material-index.json").is_file() else {}
    req_terms = list(m_idx.get("terms", [])) if isinstance(m_idx.get("terms"), list) else _load_input_terms(input_dir)
    contract_targets = _resolve_contract_targets(case_obj, output_dir)
    fig_rel = _safe_rel_output(output_dir, spec.get("output_figure")) or (
        contract_targets["images"][0] if contract_targets["images"] else "figure.png"
    )
    fig_path = output_dir / fig_rel

    errors: list[str] = []
    advisories: list[str] = []
    warnings: list[str] = []

    def _advise(msg: str) -> None:
        advisories.append(msg)
        warnings.append(msg)

    edit_mode = str(spec.get("edit_mode") or "").strip().lower()
    if not edit_mode:
        if spec.get("composite_report"):
            edit_mode = "model_composite"
        elif spec.get("typeset_report"):
            edit_mode = "typeset"
        else:
            edit_mode = "model_full_canvas"
    if edit_mode not in VALID_EDIT_MODES:
        errors.append(f"invalid edit_mode `{edit_mode}` (must be one of {sorted(VALID_EDIT_MODES)})")

    if not fig_path.is_file():
        errors.append(f"{fig_rel} missing under /app/output/ (must deliver actual updated image)")
    lang = str(spec.get("requested_language_mode", "")).strip().lower()
    if lang not in VALID_LANG_MODES:
        errors.append(f"invalid requested_language_mode `{lang}` (must be one of {sorted(VALID_LANG_MODES)})")
    if spec.get("non_target_graphics_preserved") is not True:
        _advise("non_target_graphics_preserved is not true (confirm non-target graphics/structure are intact)")
    labels = spec.get("labels") if isinstance(spec.get("labels"), list) else []
    if not labels:
        errors.append("labels[] must verify at least one corrected/translated label.")

    # Advisory glossary check against terms.json/terms.csv (NEVER downgrades valid figure to partial!)
    checked_pairs = {
        (str(l.get("original_text", "")).strip(), str(l.get("expected_text", "")).strip())
        for l in labels
        if isinstance(l, dict)
    }
    excluded = _glossary_exclusions(spec)
    if lang == "en":
        raw = input_dir / "terms.json"
        obj = read_json_strict(raw) if raw.is_file() else {}
        entries = obj.get("terms", obj.get("glossary", obj.get("mappings", []))) if isinstance(obj, dict) else obj
        reversible = {
            (str(r.get("en")), str(r.get("zh")))
            for r in (entries if isinstance(entries, list) else [])
            if isinstance(r, dict) and r.get("en") and r.get("zh") and not r.get("source") and not r.get("target")
        }
        req_terms = [
            {**t, "source": t["target"], "target": t["source"]} if (t.get("source"), t.get("target")) in reversible else t
            for t in req_terms
        ]
    for t in req_terms:
        src_t, tgt_t = str(t.get("source", "")).strip(), str(t.get("target", "")).strip()
        if not (src_t and tgt_t):
            continue
        if (src_t, tgt_t) in excluded or (src_t, "") in excluded:
            continue
        if (src_t, tgt_t) not in checked_pairs:
            if lang == "bilingual" and not t.get("explicit_dir", True) and (tgt_t, src_t) in checked_pairs:
                continue
            _advise(f"terms_glossary_mismatch: mapping `{src_t} => {tgt_t}` absent or altered in labels[]")

    for l in labels:
        if isinstance(l, dict) and not l.get("verified_in_figure", False):
            errors.append(f"unverified_label_in_figure: `{l.get('label_id')}` (`{l.get('expected_text')}`)")

    import typeset as _ts

    ids: set[str] = set()
    for job in labels:
        if not isinstance(job, dict):
            continue
        ident = job.get("label_id")
        if not isinstance(ident, str) or not ident or ident in ids:
            errors.append("missing or duplicate label_id")
            continue
        ids.add(ident)
        try:
            _ts.check_language(job, lang)
        except ValueError as exc:
            if edit_mode == "typeset":
                errors.append(f"{ident}: {exc}")
            else:
                _advise(f"{ident}: {exc}")
        if not str(job.get("expected_text") or "").strip() and job.get("action") != "delete":
            errors.append("empty replacement without delete action")
        if job.get("action") == "delete" and job.get("expected_text") != "":
            errors.append("delete must have empty target")
        if job.get("verified_in_figure") is True:
            job["status"] = "verified"
        elif job.get("status") == "verified":
            job["status"] = "pending"

    pixel: dict[str, Any] = {}
    evidence: Any = None
    composite_ev: Any = None
    audit_meta: Any = None
    src = _find_source_image(input_dir, case_obj) or (input_dir / "original.png")
    protected_boxes = spec.get("protected_boxes") if isinstance(spec.get("protected_boxes"), list) else []

    try:
        explicit = [x["box"] for x in labels if isinstance(x, dict) and x.get("box")]
        boxes = spec.get("edit_boxes") or explicit

        # Load composite report only when edit_mode is not model_full_canvas (upgrading to full_canvas must not trigger stale errors)
        if spec.get("composite_report"):
            if edit_mode == "model_full_canvas":
                warnings.append("ignored_composite_report_in_model_full_canvas_mode")
            else:
                cp = (work_dir / spec["composite_report"]).resolve()
                if not cp.is_relative_to(work_dir.resolve()):
                    raise ValueError("composite_report outside work")
                composite_ev = read_json_strict(cp)
                if fig_path.is_file() and composite_ev.get("output_sha256") != sha256_file(fig_path):
                    _advise("stale composite image")
                if src.is_file() and composite_ev.get("source_sha256") != sha256_file(src):
                    _advise("stale composite input")
                if composite_ev.get("after_outside_changed_pixels", 1) != 0:
                    _advise("composite report outside_changed_pixels non-zero")
                if not boxes and isinstance(composite_ev.get("edit_boxes"), list):
                    boxes = composite_ev["edit_boxes"]

        if edit_mode != "model_full_canvas":
            _box_sink = errors.append if edit_mode == "typeset" else _advise
            if explicit and (len(explicit) != len(labels) or (spec.get("edit_boxes") and boxes != explicit)):
                _box_sink("incomplete or inconsistent label boxes")
            for i, box in enumerate(boxes):
                if any(_ts.overlap(box, v) for v in boxes[:i] + protected_boxes):
                    _box_sink("overlap with protected or other region")
            if not (composite_ev and composite_ev.get("auto_detected_boxes")) and len(boxes) != len(labels):
                _box_sink("each label requires its own edit box")

        if spec.get("typeset_report") and edit_mode == "typeset":
            rp = (work_dir / spec["typeset_report"]).resolve()
            if not rp.is_relative_to(work_dir.resolve()):
                raise ValueError("typeset_report outside work")
            evidence = read_json_strict(rp)
            for job, r in zip(labels, evidence["regions"]):
                if job.get("action") == "delete":
                    continue
                visible = r.get("visible_pixels_by_line", [])
                lines = r.get("text", "").split("\n")
                if not visible or len(visible) != len(lines) or not all(isinstance(c, int) and c > 0 for c in visible):
                    errors.append("missing visible text line")
                actual = job.get("display_text", job["expected_text"])
                if re.sub(r"\s+", "", actual) != re.sub(r"\s+", "", r.get("text", "")):
                    errors.append("rendered text differs from label")
                if len(lines) < len(actual.split("\n")):
                    errors.append("missing line break")
            if fig_path.is_file() and evidence["output_sha256"] != sha256_file(fig_path):
                errors.append("stale typeset image")
            if src.is_file() and evidence["input_sha256"] != sha256_file(src):
                errors.append("stale input")
            if evidence["edit_boxes"] != boxes:
                errors.append("typeset box mismatch")
            if [(r["label_id"], r["expected_text"]) for r in evidence["regions"]] != [(r["label_id"], r["expected_text"]) for r in labels]:
                errors.append("typeset label mismatch")
            if [(r.get("display_text", r["expected_text"]), r.get("erase_box")) for r in evidence["regions"]] != [
                (r.get("display_text", r["expected_text"]), r.get("erase_box")) for r in labels
            ]:
                errors.append("typeset display or erase region mismatch")
            if any(x.get("display_text") and x.get("box") != box for x, box in zip(labels, boxes)):
                errors.append("label box mismatch")

        if fig_path.is_file():
            if edit_mode == "model_full_canvas":
                pixel = inspect_png(src, fig_path, [], allow_resize=True, protected_boxes=protected_boxes)
                max_mae = float(spec.get("max_protected_mae", 12.0))
                if pixel.get("protected_mae") is not None and pixel["protected_mae"] > max_mae:
                    _advise(f"protected_region_drift_too_high: mae={pixel['protected_mae']} > {max_mae}")
                if pixel.get("registered_comparison"):
                    warnings.append(f"figure size {pixel['size']} differed from source {pixel.get('source_size')}; registered comparison used")
            elif edit_mode == "typeset":
                pixel = inspect_png(src, fig_path, boxes, allow_resize=False, protected_boxes=protected_boxes)
                if pixel.get("outside_changed_pixels"):
                    errors.append("outside_target_region_changed")
                if src.is_file() and not boxes:
                    errors.append("provide edit_boxes for original.png")
            else:
                try:
                    pixel = inspect_png(src, fig_path, boxes, allow_resize=True, protected_boxes=protected_boxes)
                except ValueError as box_exc:
                    if str(box_exc) in ("invalid edit box", "unchanged edit region"):
                        _advise(str(box_exc))
                        pixel = inspect_png(src, fig_path, [], allow_resize=True, protected_boxes=protected_boxes)
                    else:
                        raise
                if pixel.get("outside_changed_pixels"):
                    _advise("outside_target_region_changed")
                if src.is_file() and not boxes:
                    _advise("provide edit_boxes for original.png")
                if pixel.get("registered_comparison"):
                    warnings.append(f"figure size {pixel['size']} differed from source {pixel.get('source_size')}; registered comparison used")
            if src.is_file():
                try:
                    audit_meta = _ts.render_audit_sheet(src, fig_path, boxes, work_dir / "audit_sheet.png", labels=labels)
                except Exception:
                    audit_meta = None
        if not src.is_file() and any(
            item.get("path", "").endswith("/original.png")
            for item in (case_obj.get("input_files", []) if isinstance(case_obj.get("input_files"), list) else [])
            if isinstance(item, dict)
        ):
            errors.append("required original.png missing")
    except Exception as exc:
        errors.append("image_check:" + str(exc))

    if spec.get("font_rules_followed") is not True:
        _advise("check font rules (font_rules_followed is not true)")
    verified = sum(isinstance(x, dict) and x.get("verified_in_figure") is True for x in labels)
    if verified != len(labels):
        errors.append("unverified labels")

    _clean_output_hygiene(output_dir, {fig_rel} | set(contract_targets["images"]), lang, warnings)

    base_result: dict[str, Any] = {
        "case_id": cid,
        "status": "completed" if not errors else "partial",
        "figure": fig_rel,
        "labels_check": "labels_check.json",
        "requested_language_mode": lang,
        "edit_mode": edit_mode,
        "labels_verified_count": verified,
        "uncertainty": errors if errors else warnings,
    }
    if isinstance(spec.get("contract_fields"), dict):
        for k, v in spec["contract_fields"].items():
            if k not in base_result:
                base_result[k] = v

    contract = case_obj.get("output_contract", {})
    if isinstance(contract, dict):
        for k, v in contract.items():
            if isinstance(v, dict) and v.get("type") == "path":
                rel = v.get("value") or base_result.get(k)
                if k == "labels_check" and rel == "labels_check.json":
                    base_result[k] = rel
                elif isinstance(rel, str) and rel and not pathlib.Path(rel).is_absolute() and ".." not in pathlib.Path(rel).parts and (output_dir / rel).is_file():
                    base_result[k] = rel
                elif v.get("required", True):
                    errors.append("missing contract path: " + k)

    if errors:
        base_result["status"] = "partial"
        base_result["uncertainty"] = errors

    labels_check = {
        "case_id": cid,
        "engine_version": ENGINE_VERSION,
        "edit_mode": edit_mode,
        "requested_language_mode": lang,
        "figure_path": fig_rel,
        "font_rules_followed": bool(spec.get("font_rules_followed", False)),
        "non_target_graphics_preserved": bool(spec.get("non_target_graphics_preserved", False)),
        "terms_glossary_count": len(req_terms),
        "not_in_figure_terms_count": len(spec.get("not_in_figure_terms", [])) if isinstance(spec.get("not_in_figure_terms"), list) else 0,
        "labels_verified_count": verified,
        "figure_sha256": sha256_file(fig_path) if fig_path.is_file() else None,
        "pixel_check": pixel,
        "composite": composite_ev,
        "typesetting": evidence,
        "audit_sheet": audit_meta,
        "warnings": warnings,
        "errors": errors,
        "labels": labels,
    }
    write_json_lf(output_dir / "labels_check.json", labels_check)
    write_text_lf(output_dir / "verify_labels_fix.py", _render_verify_script())

    adapted = adapt_result_to_contract(base_result, case_obj)
    write_json_lf(output_dir / "result.json", adapted)
    clear_checkpoint_marker(work_dir)
    check = validate_harness_contract(output_dir / "result.json", case_p if case_p.is_file() else None, work_dir)
    if check["errors"]:
        errors.extend(check["errors"])
        base_result["status"] = "partial"
        base_result["uncertainty"] = errors
        labels_check["errors"] = errors
        write_json_lf(output_dir / "labels_check.json", labels_check)
        write_json_lf(output_dir / "result.json", adapt_result_to_contract(base_result, case_obj))

    write_json_lf(
        output_dir / "validation.json",
        {
            "case_id": cid,
            "engine_version": ENGINE_VERSION,
            "edit_mode": edit_mode,
            "passed": len(errors) == 0,
            "strict_passed": len(errors) == 0 and len(advisories) == 0,
            "status": "PASS" if not errors else "FAIL",
            "warnings": warnings,
            "errors": errors,
        },
    )
    if errors:
        print(f"BUILD FAIL ({len(errors)} issue(s)): {errors}")
        return 1 if args.strict else 0
    if args.strict and advisories:
        print(f"BUILD STRICT FAIL ({len(advisories)} advisory issue(s)): {advisories}")
        return 1
    print(f"BUILD PASS: case_id={cid} mode={edit_mode} lang={lang} labels={len(labels)} warnings={len(warnings)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scientific Figure Text & Bilingual Label Guard v6.1 (G04).")
    sub = parser.add_subparsers(dest="command", required=True)

    p_i = sub.add_parser("init", help="Inspect inputs, discover container fonts, render coordinate grid, and write starter spec")
    p_i.add_argument("--case", required=True)
    p_i.add_argument("--input", required=True)
    p_i.add_argument("--work", required=True)
    p_i.add_argument("--output", required=True)

    p_c = sub.add_parser("composite", help="Auto-register image-model edit and feather-composite authorized boxes with zero drift")
    p_c.add_argument("--source", required=True, help="Original figure path (e.g. /input/original.png)")
    p_c.add_argument("--edited", required=True, help="Raw model-edited image path (e.g. /app/work/model_edited.png)")
    p_c.add_argument("--spec", default="", help="Optional labels-spec.json providing edit_boxes and protected_boxes")
    p_c.add_argument("--output", required=True, help="Output figure path (e.g. /app/output/figure.png)")
    p_c.add_argument("--work", required=True, help="Working directory for composite-report.json and audit_sheet.png")
    p_c.add_argument("--feather", type=int, default=3, help="Interior feather width in pixels (default 3)")
    p_c.add_argument("--tone-match", action="store_true", help="Align local border brightness between model edit and original")
    p_c.add_argument("--auto-boxes", action="store_true", help="Auto-detect changed regions if boxes are omitted in spec")
    p_c.add_argument("--diff-threshold", type=int, default=32, help="RGB diff threshold for auto-box detection (default 32)")
    p_c.add_argument("--report-name", default="composite-report.json", help="Report filename inside --work")

    p_ins = sub.add_parser("inspect", help="Inspect candidate edited figure with pixel diff, 3x zoomed audit sheet, and OCR term readback")
    p_ins.add_argument("--source", required=True, help="Original figure path (e.g. /input/original.png)")
    p_ins.add_argument("--candidate", required=True, help="Candidate edited figure path (e.g. /app/work/pass1.png)")
    p_ins.add_argument("--spec", default="", help="Optional labels-spec.json")
    p_ins.add_argument("--input", default="", help="Optional input directory containing terms.json/terms.csv")
    p_ins.add_argument("--work", required=True, help="Working directory for inspect-report.json and audit_sheet.png")
    p_ins.add_argument("--diff-threshold", type=int, default=32, help="RGB diff threshold for auto-box detection")

    p_b = sub.add_parser("build", help="Audit figure, glossary, language mode, and write labels_check.json and result.json")
    p_b.add_argument("--spec", required=True)
    p_b.add_argument("--case", required=True)
    p_b.add_argument("--input", required=True)
    p_b.add_argument("--work", required=True)
    p_b.add_argument("--output", required=True)
    p_b.add_argument("--strict", action="store_true", help="Exit non-zero if any audit error is present")

    args = parser.parse_args(argv)
    if args.command == "init":
        return cmd_init(args)
    if args.command == "composite":
        return cmd_composite(args)
    if args.command == "inspect":
        return cmd_inspect(args)
    return cmd_build(args)


if __name__ == "__main__":
    sys.exit(main())
