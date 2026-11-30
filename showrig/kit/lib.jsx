// Shared helpers for Showrig kit title families. Prepended to each family script.
// EffectCraft / After-Effects-style object model (app.project, comps, layers, properties).
// Essential Graphics controls (essential.*) are applied afterwards by build.py via `exec`.

function kit_comp(W, H, fps, dur, name, bg) {
    var comp = app.project.items.addComp(name, W, H, 1, dur, fps);
    comp.bgColor = bg || [0.03, 0.035, 0.05];
    return comp;
}

function kit_text(comp, str, font, size, color, strokeColor, strokeWidth) {
    var t = comp.layers.addText(str);
    var tp = t.property("ADBE Text Properties").property("ADBE Text Document");
    var d = tp.value;
    d.font = font || "InterDisplay-BlackItalic";
    d.fontSize = size || 120;
    d.fillColor = color || [1, 1, 1];
    d.justification = ParagraphJustification.CENTER_JUSTIFY;
    if (strokeColor) { d.applyStroke = true; d.strokeColor = strokeColor; d.strokeWidth = strokeWidth || 6; }
    tp.setValue(d);
    return t;
}

function kit_pos(layer, x, y) { layer.property("ADBE Transform Group").property("ADBE Position").setValue([x, y]); }
function kit_opacity(layer, expr) { layer.property("ADBE Transform Group").property("ADBE Opacity").expression = expr; }
function kit_effect(layer, name) { return layer.property("ADBE Effect Parade").addProperty(name); }

// chrome 80s fill: gradient solid, alpha-matted by the text on top, plus Light Sweep + Glow
function kit_chrome(comp, W, H, matteLayer) {
    var fill = comp.layers.addSolid([1, 1, 1], "Chrome fill", W, H, 1, comp.duration);
    kit_effect(fill, "Gradient Ramp");
    try { fill.setTrackMatte(matteLayer, TrackMatteType.ALPHA); }
    catch (e) { try { fill.trackMatteType = TrackMatteType.ALPHA; } catch (e2) {} }
    kit_effect(fill, "Light Sweep");
    kit_effect(fill, "Glow");
    return fill;
}

// writes a tiny marker line back to the host log
function kit_note(msg) { try { writeLn("KIT " + msg); } catch (e) {} }
