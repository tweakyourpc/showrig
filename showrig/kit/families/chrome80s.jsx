// chrome80s: 80s chrome title. Gradient-solid chrome matted by bold italic caps,
// orange outline + glow, Light Sweep + flare, wide-tracked. KIT config injected by build.py.
var KIT = KIT || {};
var W = KIT.width || 1920, H = KIT.height || 1080;
var FPS = KIT.fps || 30, DUR = KIT.secs || 4;
var ROLE = KIT.role || "title";

var FORMATS = {
    title: { size: 0.30, y: 0.50 },
    end: { size: 0.24, y: 0.50 },
    lower: { size: 0.11, y: 0.86 }
};
var lay = FORMATS[ROLE] || FORMATS.title;

var text = KIT.text || (ROLE === "end" ? "THE END" : ROLE === "lower" ? "lower third" : "HILL VALLEY");
var font = KIT.font || "InterDisplay-BlackItalic";
var accent = KIT.accent || [1, 0.5, 0.1];
var name = KIT.compName || ("Chrome 80s " + ROLE);

var comp = kit_comp(W, H, FPS, DUR, name, [0.03, 0.035, 0.05]);

// main title
var txt = kit_text(comp, text, font, Math.round(H * lay.size), [1, 1, 1], accent, Math.round(H * 0.005));
try { txt.property("ADBE Text Properties").property("ADBE Text Document").value.characterSpacing = 40; } catch (e) {}
kit_pos(txt, W / 2, H * lay.y);
txt.name = "Title";

// chrome fill (gradient solid matted by the title, Light Sweep + Glow)
var chrome = kit_chrome(comp, W, H, txt);

// lower-third subtitle / tagline line
if (ROLE !== "lower" && KIT.tagline) {
    var tag = kit_text(comp, KIT.tagline, font, Math.round(H * 0.028), accent, null, 0);
    kit_pos(tag, W / 2, H * (lay.y + 0.11));
}

// flare line
var line = comp.layers.addSolid(accent, "Flare line", Math.round(W * 0.5), Math.max(2, Math.round(H * 0.004)), 1, DUR);
kit_pos(line, W / 2, H * (lay.y + (ROLE === "lower" ? -0.05 : 0.16)));

// subtle in/out (outros expressed on thisComp.duration)
kit_opacity(txt, "linear(time,0,0.4,0,100) * linear(time,thisComp.duration-0.4,thisComp.duration,1,0)");

kit_note("comp " + comp.id + " layer " + txt.index + " role " + ROLE + " " + W + "x" + H);
