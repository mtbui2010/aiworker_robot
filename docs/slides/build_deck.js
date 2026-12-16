// Builds vla_pipeline_sg2.pptx: how data is made and pi0.5 is fine-tuned and run on the AI Worker SG2.
// Needs pptxgenjs, and the apply_theme.js helper of the pptx skill when THEME_HELPER points to it.
// usage: node build_deck.js [out.pptx]
const path = require("path");
const pptxgen = require("pptxgenjs");

const HERE = __dirname;
const OUT = process.argv[2] || path.join(HERE, "vla_pipeline_sg2.pptx");

const THEME = {
  name: "SG2 VLA",
  headFontFace: "Calibri",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "1B2330", lt1: "FFFFFF", dk2: "10263B", lt2: "EEF3F6",
    accent1: "0F7C8C", accent2: "E0782F", accent3: "3E8E5A", accent4: "B23A48",
    accent5: "5B6C80", accent6: "8AB6C1", hlink: "0F7C8C", folHlink: "5B6C80",
  },
};

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5 in
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "From teleoperation to a running VLA policy on the AI Worker SG2";
const C = pres.SchemeColor;

const titleBox = (color, extra) => ({
  placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.35, w: 12.1, h: 0.8, fontSize: 32, bold: true, color, align: "left", valign: "middle", margin: 0, ...extra }, text: "" },
});
pres.defineSlideMaster({ title: "COVER", background: { color: THEME.colors.dk2 }, objects: [titleBox(C.background1, { y: 1.9, h: 1.9, fontSize: 42 })] });
pres.defineSlideMaster({ title: "SECTION", background: { color: THEME.colors.dk2 }, objects: [titleBox(C.background1, { y: 2.8, fontSize: 40 })] });
pres.defineSlideMaster({
  title: "CONTENT", background: { color: "FFFFFF" }, objects: [titleBox(C.text2)],
  slideNumber: { x: 12.3, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: C.accent5 },
});

let section = "";
function startSection(name) { section = name; pres.addSection({ title: name }); }

function slide(title, notes, master = "CONTENT") {
  const s = pres.addSlide({ masterName: master, sectionTitle: section });
  s.addText(title, { placeholder: "title" });
  if (notes) s.addNotes(notes);
  return s;
}

function divider(name, heading, line) {
  startSection(name);
  const s = slide(heading, line, "SECTION");
  s.addText(line, { x: 0.6, y: 3.75, w: 12, h: 0.6, fontSize: 20, color: C.accent6, isTextBox: true, margin: 0 });
}

function text(s, value, x, y, w, h, extra = {}) {
  s.addText(value, { x, y, w, h, fontSize: 16, color: C.text1, isTextBox: true, margin: 0, valign: "top", ...extra });
}

function bullets(s, items, x, y, w, h, extra = {}) {
  const runs = items.map((t, i) => ({ text: t, options: { bullet: true, breakLine: i < items.length - 1 } }));
  text(s, runs, x, y, w, h, { paraSpaceAfter: 9, ...extra });
}

// A tinted card with a heading and body text
function card(s, x, y, w, h, head, body, color = C.accent1) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, fill: { color: C.background2 }, line: { color: C.background2 }, rectRadius: 0.08 });
  text(s, head, x + 0.2, y + 0.16, w - 0.4, 0.4, { fontSize: 17, bold: true, color });
  text(s, body, x + 0.2, y + 0.65, w - 0.4, h - 0.8, { fontSize: 14 });
}

// A row of numbered boxes joined by arrows
function flow(s, steps, y, h = 1.7) {
  const gap = 0.3, w = (12.1 - gap * (steps.length - 1)) / steps.length;
  steps.forEach(([head, body], i) => {
    const x = 0.6 + i * (w + gap);
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, fill: { color: C.accent1 }, line: { color: C.accent1 }, rectRadius: 0.08 });
    text(s, [{ text: head, options: { bold: true, fontSize: 16, breakLine: true } }, { text: body, options: { fontSize: 14 } }],
      x + 0.1, y + 0.12, w - 0.2, h - 0.24, { color: C.background1, align: "center", valign: "middle" });
    if (i < steps.length - 1)
      s.addShape(pres.shapes.RIGHT_ARROW, { x: x + w + 0.04, y: y + h / 2 - 0.13, w: 0.22, h: 0.26, fill: { color: C.accent2 }, line: { color: C.accent2 } });
  });
}

function code(s, lines, source, x, y, w, h, size = 13) {
  s.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { color: C.text2 }, line: { color: C.text2 } });
  text(s, lines, x + 0.18, y + 0.14, w - 0.36, h - 0.28, { fontFace: "Courier New", fontSize: size, color: C.background1 });
  text(s, source, x, y + h + 0.06, w, 0.28, { fontSize: 11, italic: true, color: C.accent5 });
}

function table(s, rows, x, y, w, colW, size = 14) {
  const data = rows.map((r, i) => r.map((cell) => ({
    text: cell,
    options: i === 0 ? { bold: true, color: C.background1, fill: { color: C.accent1 } } : { fill: { color: i % 2 ? C.background2 : C.background1 } },
  })));
  s.addTable(data, { x, y, w, colW, fontSize: size, color: C.text1, border: { type: "solid", pt: 0.75, color: "D5DEE5" }, valign: "middle", margin: 0.07 });
}

function picture(s, file, x, y, w, h, caption) {
  s.addImage({ path: path.join(HERE, "img", file), x, y, w, h, altText: caption });
  text(s, caption, x, y + h + 0.06, w, 0.28, { fontSize: 11, color: C.accent5 });
}

// A statement across the bottom of a slide
function takeaway(s, value, y = 6.35) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.6, y, w: 12.1, h: 0.6, fill: { color: C.background2 }, line: { color: C.background2 }, rectRadius: 0.08 });
  text(s, value, 0.8, y, 11.7, 0.6, { fontSize: 16, bold: true, color: C.text2, valign: "middle" });
}

// ---------------------------------------------------------------- opening
startSection("Opening");
{
  const s = slide("From teleoperation to a running VLA policy", "Audience: engineers building another framework. Goal: see the contracts between the stages, so that parts can be reused.", "COVER");
  s.addText("How we make data, fine-tune pi0.5 and run it on the ROBOTIS AI Worker SG2", { x: 0.6, y: 3.95, w: 12, h: 0.6, fontSize: 22, color: C.accent6, isTextBox: true, margin: 0 });
  s.addText("Status of 17 December 2026: the pipeline runs end to end; the policy does not yet complete the task reliably", { x: 0.6, y: 6.5, w: 12, h: 0.4, fontSize: 14, color: C.background1, isTextBox: true, margin: 0 });
}
{
  const s = slide("Six stages connected by a few explicit contracts", "The one example used through the whole talk is the task 'bin the bottle': pick up a bottle and put it in a box, with both arms.");
  flow(s, [["Teleop", "leader arms drive the robot"], ["Record", "one folder per episode"], ["Export", "LeRobot v3 dataset"], ["Train", "fine-tune pi0.5"], ["Serve", "vlaserve over HTTP"], ["Run", "skill moves the arms"]], 1.7, 1.8);
  table(s, [["Stage", "Code lives in", "Hands over"],
    ["Teleop, record, export", "robot_teleop, robotapp", "meta.json + streams.npz, then a LeRobot dataset"],
    ["Train", "LeRobot 0.6.1 + our config", "checkpoint folder"],
    ["Serve", "vlaserve", "action chunks"],
    ["Run", "aiworker_robot (skill vla_bin) on robot_agent", "joint commands, run log"]], 0.6, 3.9, 12.1, [3.0, 4.2, 4.9]);
  takeaway(s, "To reuse: keep the contracts (names, order, units, rate, image preparation), swap the robot-specific ends");
}
{
  const s = slide("The task: put a bottle into a box with two arms", "Frames are taken from the recorded dataset, head camera. Instruction given to the policy: 'bin the bottle'.");
  picture(s, "head_2.jpg", 0.6, 1.5, 3.9, 2.21, "Start: bottle and box on the table");
  picture(s, "head_14.jpg", 4.7, 1.5, 3.9, 2.21, "Both arms approach and grasp");
  picture(s, "head_26.jpg", 8.8, 1.5, 3.9, 2.21, "The bottle goes into the box");
  card(s, 0.6, 4.3, 3.9, 1.8, "Robot", "ROBOTIS AI Worker SG2: two 7-joint arms with grippers, a lift and head");
  card(s, 4.7, 4.3, 3.9, 1.8, "Data so far", "40 episodes, 24,385 frames at 15 Hz (about 27 minutes of motion)");
  card(s, 8.8, 4.3, 3.9, 1.8, "Policy", "pi0.5 (a vision-language-action model), fine-tuned on one GPU with 24 GB");
}

// ---------------------------------------------------------------- ideas
divider("Ideas", "1. The ideas", "What a VLA is, what pi0.5 does, and what we train");
{
  const s = slide("A VLA maps images, state and words to future joint targets", "VLA = vision-language-action model. It is not a planner: it outputs the next few seconds of motion and is asked again as the robot moves.");
  picture(s, "head_2.jpg", 0.6, 1.5, 3.2, 1.81, "head, 848 x 480");
  picture(s, "wrist_l_8.jpg", 0.6, 3.8, 1.5, 2.0, "wrist_l, 480 x 640");
  picture(s, "wrist_r_20.jpg", 2.3, 3.8, 1.5, 2.0, "wrist_r, 480 x 640");
  card(s, 4.3, 1.5, 3.2, 4.6, "Inputs", "3 RGB images\n\nState: 16 numbers (7 joints + 1 gripper per arm), radians\n\nInstruction: \"bin the bottle\"");
  card(s, 7.9, 1.9, 1.9, 3.8, "Policy", "pi0.5", C.accent2);
  card(s, 10.2, 1.5, 2.5, 4.6, "Output", "A chunk of 50 future actions, each 16 numbers\n\n50 steps at 15 Hz = 3.3 s of motion", C.accent3);
  s.addShape(pres.shapes.RIGHT_ARROW, { x: 7.55, y: 3.65, w: 0.3, h: 0.3, fill: { color: C.accent2 }, line: { color: C.accent2 } });
  s.addShape(pres.shapes.RIGHT_ARROW, { x: 9.85, y: 3.65, w: 0.3, h: 0.3, fill: { color: C.accent2 }, line: { color: C.accent2 } });
}
{
  const s = slide("Imitation learning: the policy copies what the operator did", "No reward and no simulator are used. The model only sees examples, so whatever varies in the examples is what it can cope with.");
  flow(s, [["Demonstrate", "a person drives the robot with leader arms"], ["Store pairs", "what the robot saw, and the command at that moment"], ["Learn", "predict the next 50 commands"], ["Replay live", "the same inputs now come from the real cameras"]], 1.7, 2.0);
  card(s, 0.6, 4.1, 5.9, 2.0, "Good", "Nothing about the task is programmed. A new task is new episodes plus a new instruction.");
  card(s, 6.8, 4.1, 5.9, 2.0, "The catch", "Inconsistent demonstrations, or a scene that differs from the recording, show up directly as bad motion.", C.accent4);
}
{
  const s = slide("pi0.5: a large frozen vision-language model plus a small action expert", "As implemented in LeRobot's pi05 policy. The state is turned into text tokens inside the prompt; 16 dimensions are padded to 32. Actions are generated by flow matching: start from noise and refine in 10 steps.");
  card(s, 0.6, 1.6, 3.9, 3.4, "Backbone (frozen)", "PaliGemma-based. Reads the 3 images, resized to 224 x 224, and the prompt with the instruction and the state.\n\nWe do not change its weights.");
  card(s, 4.7, 1.6, 3.9, 3.4, "Action expert (trained)", "A smaller transformer that turns random noise into 50 actions, in 10 denoising steps, while looking at the backbone's features.", C.accent2);
  card(s, 8.8, 1.6, 3.9, 3.4, "Normalisation", "State and actions are scaled by per-dimension quantiles computed from our dataset. The statistics travel with the checkpoint.", C.accent3);
  takeaway(s, "Expert-only training fits a 24 GB GPU and needs far less data than training the whole model", 5.4);
}

// ---------------------------------------------------------------- data
divider("Data", "2. Making data", "Teleoperate, record, export: where most of the work is");
{
  const s = slide("Teleop: the robot arms copy the leader arms while a pedal is held", "Absolute follow. Before following, the follower walks to the leader pose; speed depends on how far away it is. Releasing the pedal stops. SG2 values are from profiles/robots/ffw_sg2.yaml in robot_teleop.");
  table(s, [["Largest joint gap", "Behaviour", "Speed"],
    ["up to 0.5 rad", "walk to the leader pose, then follow", "0.6 rad/s"],
    ["0.5 to 1.0 rad", "walk slowly, speed up when close", "0.4 rad/s"],
    ["1.0 to 2.0 rad", "walk very slowly", "0.2 rad/s"],
    ["more than 2.0 rad", "refuse to start", "none"]], 0.6, 1.6, 7.4, [2.0, 4.0, 1.4], 15);
  card(s, 8.4, 1.6, 4.3, 2.6, "Grippers", "Follower = leader + 0.3 rad, clamped to 0 (open) ... 1.1 (closed)");
  card(s, 8.4, 4.4, 4.3, 1.7, "Reusable idea", "A start-pose gate and speed tiers, whatever the leader device is", C.accent3);
  takeaway(s, "Operators find the leader arms hard to control: this limits how much good data we get");
}
{
  const s = slide("Record: one folder per episode, every stream with its own timestamps", "The recorder accepts start(prompt), stop(success or failure) and discard. Nothing is resampled at recording time; alignment happens at export, so it can be redone.");
  code(s, "<episode>/\n  meta.json      prompt, label, joint names,\n                 camera hints\n  streams.npz    <name>_t  receive times (s)\n                 <name>    N x D values\n                 state, action_*, gripper_cmd,\n                 body\n  head/000000.jpg ...\n  wrist_l/...    wrist_r/...", "robot_teleop/robot_teleop/recorder_core.py", 0.6, 1.5, 6.6, 3.7, 15);
  card(s, 7.6, 1.5, 5.1, 1.7, "State", "Follower joint positions, as measured");
  card(s, 7.6, 3.4, 5.1, 1.8, "Action", "Leader command, filtered (the raw one is stored too). This is what the policy learns to output.", C.accent2);
  takeaway(s, "Keep raw, timestamped streams: every later decision (rate, delay, crop) stays reversible", 5.9);
}
{
  const s = slide("Datasets are named folders, chosen on the record screen", "Added after old and new episodes started to pile up in one list. The export lives under vla_data/lerobot.");
  code(s, "vla_data/\n  .current_set             bin_bottle_261215\n  bin_bottle_261215/       one dataset\n    raw/        episodes as recorded\n    edits/      trims\n    exports/    export manifests\n    trash/      deleted episodes\n  lerobot/\n    sg2_bin_v3/            training input", "data folder layout (robotapp record screen: pick, + New)", 0.6, 1.5, 6.6, 3.9, 15);
  bullets(s, ["One task and one way of doing it per dataset", "Record, label success or failure, discard bad takes immediately", "Trim dead time before export: idle frames teach the policy to stand still", "Do 3 dry episodes and check the export before recording 40"], 7.7, 1.6, 5.0, 4.0, { fontSize: 18 });
}
{
  const s = slide("Image preparation is part of the model: do it identically everywhere", "The export manifest (meta/kcare_export.json) is the truth: wrists rotated 90 degrees, head 848x480. A robot profile still says 270 for the wrist cameras, which is wrong for this data.");
  picture(s, "head_2.jpg", 0.6, 1.5, 4.6, 2.61, "head: ZED left image, stored at 848 x 480");
  picture(s, "wrist_l_8.jpg", 5.5, 1.5, 2.0, 2.67, "wrist_l: turned 90 deg");
  picture(s, "wrist_r_20.jpg", 7.8, 1.5, 2.0, 2.67, "wrist_r: turned 90 deg");
  card(s, 10.1, 1.5, 2.6, 3.0, "Pitfall", "A wrong rotation raises no error. The policy just behaves badly.", C.accent4);
  table(s, [["Step", "Who applies it"], ["rotate, then size", "exporter (training data) and vla_bin (live frames)"], ["resize with pad to 224 x 224", "the model side, from the checkpoint's spec"]], 0.6, 4.9, 12.1, [4.0, 8.1]);
}
{
  const s = slide("Export turns raw episodes into a LeRobot v3 dataset", "Shortened from tools/export_lerobot.py. Episodes that cannot be aligned are skipped and listed in a report, with the share of stale or future images.");
  code(s, "for entry in manifest['episodes']:\n    meta, arr = X.episode_arrays(raw, entry, manifest)\n    for i in range(len(arr['t'])):\n        frame = {'observation.state': arr['state'][i],\n                 'action': arr['action'][i],\n                 'task': entry['prompt']}\n        for cam in cams:\n            jpg = int(arr[f'{cam}_index'][i])\n            frame[f'observation.images.{cam}'] = reader(\n                folder / cam / f'{jpg:06d}.jpg', cam, mode)\n        ds.add_frame(frame)\n    ds.save_episode()", "robot_teleop/tools/export_lerobot.py (excerpt, shortened)", 0.6, 1.5, 7.4, 4.3, 14);
  table(s, [["Feature", "Shape"], ["observation.state", "16"], ["action", "16"], ["images.head", "480 x 848 x 3"], ["images.wrist_l", "640 x 480 x 3"], ["images.wrist_r", "640 x 480 x 3"]], 8.4, 1.5, 4.3, [2.5, 1.8]);
  text(s, "Order of the 16 values: left joints 1-7, left gripper, right joints 1-7, right gripper. 15 Hz.", 8.4, 4.4, 4.3, 1.2, { fontSize: 16 });
  takeaway(s, "This table is the contract between your robot and the model", 6.35);
}

// ---------------------------------------------------------------- training
divider("Training", "3. Training", "Fine-tuning pi0.5 on one GPU, and reading the result honestly");
{
  const s = slide("Configuration that ran: expert-only, batch 8, 10,000 steps", "Values from the saved train_config.json of the augmented run. GPU: RTX PRO 5000, 24 GB. About 2.2 s per step: roughly 6 h of training plus 1 h of evaluation.");
  table(s, [["Setting", "Value", "Setting", "Value"],
    ["base model", "lerobot/pi05_base", "batch size", "8"],
    ["trained part", "action expert only", "steps", "10,000"],
    ["vision encoder", "frozen", "learning rate", "2.5e-5"],
    ["chunk size", "50", "warm-up", "1,000 steps"],
    ["image size", "224 x 224", "checkpoint every", "1,000 steps"],
    ["normalisation", "quantiles", "validation split", "0.2 (8 episodes)"],
    ["precision", "bfloat16", "denoising steps", "10"]], 0.6, 1.6, 12.1, [2.8, 3.3, 2.8, 3.2], 16);
  takeaway(s, "One run is about 7.3 hours on this GPU, so two variants fit in one night and a day", 5.6);
}
{
  const s = slide("Training is one command with a config file, run offline", "The base model (14.5 GB) and the PaliGemma tokenizer need an accepted licence on Hugging Face and one download; after that training runs offline. Only LeRobot 0.6.1 worked for us.");
  code(s, "#!/usr/bin/env bash\n# usage: train.sh NAME\nexport HF_HOME=$FT/hf HF_HUB_OFFLINE=1 \\\n       TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false\nexec lerobot-train --config_path=\"$FT/sg2_aug/$1.json\" \\\n     > \"$FT/logs/$1.log\" 2>&1", "ft/sg2_aug/train.sh (kept outside the repositories)", 0.6, 1.5, 7.6, 2.4, 14);
  code(s, "\"dataset\": {\n  \"episodes\": [ ...32 train..., ...8 val... ],\n  \"eval_split\": 0.2,\n  \"image_transforms\": {\"enable\": true}\n},\n\"eval_steps\": 1000, \"save_freq\": 1000,\n\"steps\": 10000, \"batch_size\": 8", "keys of the run config that we changed", 0.6, 4.4, 7.6, 2.2, 14);
  card(s, 8.6, 1.5, 4.1, 2.4, "Before a long run", "A 40-step smoke run: check the log says which episodes are train and val, and that the loss prints.");
  card(s, 8.6, 4.2, 4.1, 2.4, "Version trap", "0.4.4 has no pi extra; 0.5.1 lacks a processor the checkpoint needs.", C.accent4);
}
{
  const s = slide("Hold out whole episodes, spread over the ways of doing the task", "LeRobot takes the LAST ceil(n x split) episodes of each task, keeping the order of the list. So the chosen validation episodes are put at the end of dataset.episodes.");
  code(s, "VAL = [3, 5, 12, 13, 21, 31, 33, 36]\nTRAIN = [i for i in range(40) if i not in VAL]\n\n# LeRobot holds out the last 20 % of this list\nconfig['dataset']['episodes'] = TRAIN + VAL\nconfig['dataset']['eval_split'] = 0.2", "ft/sg2_aug/make_configs.py (the idea)", 0.6, 1.6, 7.4, 2.8, 15);
  card(s, 8.4, 1.6, 4.3, 2.8, "Why episodes, not frames", "Neighbouring frames are nearly identical. A frame-level split would test on data the model has seen.");
  card(s, 0.6, 4.9, 12.1, 1.5, "What this validation set cannot tell you", "All 40 episodes were recorded in the same room and lighting. It measures fit to held-out demonstrations, not robustness, and not success on the robot.", C.accent4);
}
{
  const s = slide("Validation loss bottoms out at step 3000, with or without augmentation", "Same loss as training (flow matching), computed on the 8 held-out episodes. Each variant was trained once. The non-augmented run was stopped after step 8000.");
  const labels = ["1k", "2k", "3k", "4k", "5k", "6k", "7k", "8k"];
  s.addChart(pres.charts.LINE, [
    { name: "with augmentation", labels, values: [0.0769, 0.0754, 0.0732, 0.0759, 0.0784, 0.0793, 0.0822, 0.0827] },
    { name: "without augmentation", labels, values: [0.0765, 0.0753, 0.0732, 0.0762, 0.0791, 0.0795, 0.0824, 0.0831] },
  ], {
    x: 0.6, y: 1.4, w: 8.6, h: 4.7, chartColors: [THEME.colors.accent1, THEME.colors.accent2], lineSize: 2.5,
    showLegend: true, legendPos: "b", legendFontSize: 13, showTitle: false,
    valAxisMinVal: 0.07, valAxisMaxVal: 0.086, valAxisLabelFormatCode: "0.000", valGridLine: { color: "D5DEE5", size: 0.5 }, catGridLine: { style: "none" },
    showValAxisTitle: true, valAxisTitle: "validation loss (axis starts at 0.070)", showCatAxisTitle: true, catAxisTitle: "training step",
    catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", altText: "Validation loss against step for both variants",
  });
  card(s, 9.5, 1.5, 3.2, 2.2, "Read", "Both reach 0.0732 at 3k, then rise: the model starts to memorise 32 episodes.");
  card(s, 9.5, 3.9, 3.2, 2.2, "Do not read", "Augmentation is not shown useless: its purpose is robustness, which this set does not test.", C.accent4);
}
{
  const s = slide("Pick the checkpoint by validation loss, then give it a name", "add_alias.py reads eval_loss from the log, takes the best saved step and adds an alias to the server's model list. The name is all the robot side needs to know.");
  code(s, "# ~/.config/vlaserve/models.yaml\nsg2-bin-aug:\n  source: .../pi05_sg2_bin_v3_aug/checkpoints/\n          003000/pretrained_model\n  profile: ~/.config/vlaserve/sg2-bin.yaml\n\n# the profile: what the robot must send\nname: sg2-bin\nfps: 15\ncameras: {head: head, wrist_l: wrist_l,\n          wrist_r: wrist_r}\nstate_dim: 16\naction_dim: 16", "vlaserve model alias and profile (shortened)", 0.6, 1.5, 7.2, 4.6, 14);
  table(s, [["Alias", "What it is", "Val loss"], ["sg2-bin", "first run, all 40 episodes, step 10000", "none"], ["sg2-bin-aug", "augmented, step 3000", "0.0732"], ["sg2-bin-noaug", "not augmented, step 3000", "0.0732"]], 8.1, 1.5, 4.6, [1.55, 2.15, 0.9], 14);
  text(s, "The two new ones have not been tried on the robot yet.", 8.1, 4.4, 4.5, 0.8, { fontSize: 16, color: C.accent4 });
}

// ---------------------------------------------------------------- running
divider("Running", "4. Running it on the robot", "Server, client, control loop, safety and logs");
{
  const s = slide("The model runs in a server; the robot side is a thin client", "vlaserve keeps the GPU process separate from the robot process. The body of /v1/act is msgpack with model, observation {images, state, task} and an optional seed.");
  flow(s, [["Robot process", "cameras, joint states, safety"], ["POST /v1/act", "images as JPEG, state, instruction"], ["vlaserve :11450", "loads the alias, runs pi0.5"], ["Reply", "action chunk, names, timings"]], 1.6, 1.6);
  table(s, [["Route", "Use"], ["GET /health, GET /v1/models", "is it up, which aliases exist"], ["GET /v1/spec?model=", "expected cameras, state and action size, rate"], ["POST /v1/models/load | unload | reset", "manage the model and its state"], ["POST /v1/act", "observation in, actions out"]], 0.6, 3.6, 12.1, [4.6, 7.5]);
  code(s, "make run MODEL=sg2-bin-aug HF_CACHE=/path/to/hf OFFLINE=1", "in the vlaserve repository", 0.6, 5.9, 12.1, 0.55, 15);
}
{
  const s = slide("The client prepares images and sends one observation", "From vlaserve/client.py. The server's spec tells the client which resize rule to use, so the robot code does not hard-code the model's input size.");
  code(s, "def act(self, images, state=None, task=None, seed=None, model=None):\n    obs = {\"images\": {k: self.prepare(v, model) for k, v in images.items()}}\n    if state is not None:\n        obs[\"state\"] = np.asarray(state, dtype=np.float32)\n    if task is not None:\n        obs[\"task\"] = task\n    body = {\"model\": model or self.model, \"observation\": obs}\n    r = self._check(self._http.post(f\"{self.url}/v1/act\",\n            content=codec.packb(body),\n            headers={\"content-type\": \"application/msgpack\"}))\n    out = codec.unpackb(r.content)\n    return Chunk(actions=np.array(out[\"actions\"]), ...)", "vlaserve/vlaserve/client.py (excerpt, shortened)", 0.6, 1.5, 12.1, 4.5, 15);
}
{
  const s = slide("Acting and thinking run in parallel: stale actions are dropped", "A control thread sends one action every 1/15 s. An inference thread asks for the next chunk when half of the current one is left. Actions that correspond to moves already made while the server was computing are thrown away.");
  code(s, "def on_chunk(self, actions, executed_at_obs):\n    usable = actions[: self.execute_steps]\n    # moves made since the observation was taken\n    stale = max(0, self.executed - executed_at_obs)\n    self._q = list(usable[stale:])\n\ndef pop(self):\n    if not self._q:\n        return None          # stall: the robot waits\n    self.executed += 1\n    return self._q.pop(0)", "vlaserve/vlaserve/client.py, class ActionQueue (shortened)", 0.6, 1.5, 7.4, 4.3, 15);
  card(s, 8.4, 1.5, 4.3, 2.0, "Why it matters", "Without it the arm repeats a part of the motion after every reply.");
  card(s, 8.4, 3.8, 4.3, 2.0, "Fully reusable", "Pure logic with no robot and no clock: unit-testable, works for any action space.", C.accent3);
}
{
  const s = slide("Every action passes a limiter before it reaches the arms", "limit_action in aiworker_robot/skills/vla_bin.py. This skill publishes on the leader command topics directly, so the motion service's speed cap does not apply and the skill has to limit on its own.");
  code(s, "def limit_action(target, current, fps):\n    gap = target - current\n    for index in range(len(NAMES)):\n        if (index not in GRIPPERS\n                and abs(gap[index]) > CONFIG['max_jump']):\n            raise JumpTooBig(...)     # stop the run\n    step = np.array([CONFIG['gripper_speed_limit'] if i in GRIPPERS\n                     else CONFIG['arm_speed_limit']\n                     for i in range(len(NAMES))]) / fps\n    return current + np.clip(gap, -step, step)", "aiworker_robot/aiworker_robot/skills/vla_bin.py (excerpt)", 0.6, 1.5, 8.4, 4.0, 13);
  table(s, [["Limit", "Value"], ["arm speed", "1.0 rad/s"], ["gripper speed", "3.0 rad/s"], ["max jump", "0.6 rad"], ["rate", "15 Hz"]], 9.3, 1.5, 3.4, [1.9, 1.5]);
  takeaway(s, "99 % of the demonstrated motion is below 0.55 rad/s: the arm limit is about twice that", 5.8);
}
{
  const s = slide("Safety is layered, and the physical E-STOP is on top", "A person holds the E-STOP during every run. 'execute=False' is a dry run that reads and asks the policy but sends nothing.");
  table(s, [["Layer", "What it does"],
    ["Physical E-STOP", "wins over all software; held by a person during every run"],
    ["Start-pose gate", "refuses to move unless the arms start within 0.15 rad of the training start poses"],
    ["Policy spec check", "the server's cameras and sizes must match what the skill sends"],
    ["Limiter", "speed limit per tick; a too distant target stops the run; values cut to joint limits; NaN sends nothing"],
    ["Stale camera", "a camera silent for more than 1 s stops the run"],
    ["End of run", "for any reason, the arms are commanded to stay where they are"],
    ["Time cap", "70 s by default, at most 120 s"]], 0.6, 1.5, 12.1, [2.9, 9.2], 16);
}
{
  const s = slide("The skill is one command; its log explains each run", "Logging is off by default. end.txt says why the run ended: done, time limit, stop or error. The log answered most of our 'why did it not work' questions.");
  code(s, "vla_bin::bin the bottle                      # moves the arms\nvla_bin::inputs=\"bin the bottle\", execute=False\nvla_bin::inputs=\"bin the bottle\", seconds=90\nvla_bin::inputs=\"bin the bottle\", log=True", "typed to the robot agent", 0.6, 1.5, 12.1, 1.6, 15);
  table(s, [["File in the run folder", "Content"], ["steps.csv", "per action: time, policy target, measured state, what was sent"], ["images/", "the three frames of every observation, as the policy saw them"], ["end.txt", "why the run ended"]], 0.6, 3.6, 12.1, [3.4, 8.7], 16);
  takeaway(s, "Log target, measured and sent separately: it separates a bad policy from a bad limiter or a bad robot", 5.7);
}

// ---------------------------------------------------------------- difficulties
divider("Difficulties", "5. What was hard", "Symptoms, causes, what we did, and what is still open");
{
  const s = slide("Data: little of it, and not done one way", "The grasp count: for each episode, whether each arm's gripper closed almost fully (holding the bottle's neck) or stayed wider (holding its body). The link between this and the robot failures is a hypothesis.");
  table(s, [["Problem", "Evidence", "Status"],
    ["Mixed grasp styles", "4 left/right combinations of neck and body grasp: 17, 15, 5 and 3 episodes", "open: record one style"],
    ["Few episodes", "validation loss rises after step 3000", "open: record 50-60 more"],
    ["Operator in the images", "the person and a laptop are visible behind the table, and will not be there at run time", "hypothesis, not tested"],
    ["Leader lags the robot", "leader action is 0.6-0.87 s ahead of the follower state", "open, not corrected"],
    ["Hard to teleoperate", "operators report it", "comparing devices"]], 0.6, 1.5, 12.1, [2.7, 6.8, 2.6], 15);
  takeaway(s, "Decide the grasp, the scene and who may be in view before the first episode", 5.6);
}
{
  const s = slide("Training and serving: the errors were mostly in the environment", "All of these happened here.");
  table(s, [["Symptom", "Cause", "What to do"],
    ["pi0.5 will not load or train", "LeRobot version without the pi parts", "pin 0.6.1"],
    ["gated repository error", "PaliGemma licence not accepted or not cached", "accept, download once, then offline"],
    ["server unreachable / connection refused", "model server not running", "start it, check /health"],
    ["no recent frame from camera head", "camera stream not running", "check the camera before the run"],
    ["cannot write the run log", "workspace mounted read-only in the container", "explicit switch for a writable mount"],
    ["no val loss", "first run had no held-out set", "set the split before training"]], 0.6, 1.5, 12.1, [3.8, 4.4, 3.9], 15);
}
{
  const s = slide("Running: deciding that a task is finished is a problem of its own", "The policy has no 'done' output. We infer it from the gripper and from stillness, and every rule of this kind can be wrong.");
  table(s, [["Observed on the robot", "What we changed"],
    ["runs ended before the task was finished", "longer time cap (70 s, up to 120 s)"],
    ["no clear end of a run", "done = a gripper closed and opened again, then the arms stood still for 2 s, with no gripper still holding"],
    ["'missed grasp' stop while the bottle was held", "a neck grasp reads like an empty gripper: the rule is now off unless miss=True"],
    ["hard to know why a run stopped", "end.txt in the run log"]], 0.6, 1.5, 12.1, [4.6, 7.5], 16);
  takeaway(s, "Check every heuristic against the training data before trusting it on the robot", 5.2);
}
{
  const s = slide("What is not proven yet", "Say this openly to anyone who wants to reuse the pipeline.");
  card(s, 0.6, 1.6, 5.9, 2.2, "Success on the robot", "The first model does not complete the task reliably. No success rate has been measured. The two new models are untested.", C.accent4);
  card(s, 6.8, 1.6, 5.9, 2.2, "Causes of failure", "Mixed grasps, little data and scene differences are hypotheses from the data and logs, not measured causes.", C.accent4);
  card(s, 0.6, 4.1, 5.9, 2.2, "Augmentation", "No gain in validation loss; its effect on robustness is unmeasured.");
  card(s, 6.8, 4.1, 5.9, 2.2, "Next measurement", "10 runs per model with the same bottle positions, then repeat with changed lighting.", C.accent3);
}

// ---------------------------------------------------------------- reuse
divider("Reuse", "6. Using it in your framework", "What to keep, what to replace, and in which order");
{
  const s = slide("Keep the logic, replace the robot ends", "The right column is the work of porting.");
  table(s, [["Part", "Reuse as is", "Replace for your robot"],
    ["Teleop", "start-pose gate, speed tiers", "leader device, topics, joint map"],
    ["Recorder", "raw timestamped streams, success labels", "stream sources, camera list"],
    ["Export", "manifest, alignment, report", "names, order, sizes, rotation"],
    ["Training", "config, episode split, checkpoint choice", "dataset, state and action size"],
    ["Serving", "vlaserve, chunk executor", "a profile file and an alias"],
    ["Run", "limiter, dry run, logs, hold on exit", "limits, start poses, topics, done rule"]], 0.6, 1.5, 12.1, [2.0, 4.9, 5.2], 16);
}
{
  const s = slide("A new robot or task in eight steps", "Each step has a check: do not move on until it passes.");
  table(s, [["#", "Step", "Check before moving on"],
    ["1", "Fix the contract: names, order, units, rate, cameras", "written down in one manifest"],
    ["2", "Teleop with a start gate and a stop", "stop works; no jump at start"],
    ["3", "Record 3 episodes", "no missing or stale streams"],
    ["4", "Export and look at frames and curves", "images upright, actions match motion"],
    ["5", "10-40 step training smoke run", "loss prints, split is as planned"],
    ["6", "Record one task, one style; train; keep a validation set", "best checkpoint chosen by val loss"],
    ["7", "Dry run against live cameras", "targets near the current pose"],
    ["8", "Real runs with the E-STOP held, logging on", "success counted over repeated runs"]], 0.6, 1.5, 12.1, [0.6, 6.3, 5.2], 15);
}
{
  const s = slide("Summary", "Close with questions.", "COVER");
  bullets(s, ["One contract (16 values, 3 cameras, 15 Hz) runs from recording to control", "Fine-tuning fits one 24 GB GPU: about 7 hours per run", "The limit today is data: consistency and quantity, then robot evaluation"], 0.6, 4.0, 12, 2.2, { fontSize: 20, color: C.background1 });
}

// ---------------------------------------------------------------- appendix
startSection("Appendix");
{
  const s = slide("Appendix: the command sent to the arms", "One trajectory point per arm, 0.1 s ahead, on /leader/joint_trajectory_command_broadcaster_left and _right.");
  code(s, "def send(self, action):\n    values = dict(zip(self.names, (float(v) for v in action)))\n    broken = [n for n, v in values.items() if not np.isfinite(v)]\n    if broken:   # NaN passes a min / max cut: nothing is sent\n        raise RuntimeError('the command is not a number ...')\n    self.check_service()\n    for side in SIDES:\n        joints = SIDE_JOINTS[side]\n        low_high = [JOINT_LIMITS[j] for j in joints]\n        self.publisher.publish(side, joints,\n            [min(max(values[j], lo), hi)\n             for j, (lo, hi) in zip(joints, low_high)])", "aiworker_robot/aiworker_robot/skills/_vla_io.py (excerpt)", 0.6, 1.5, 12.1, 4.7, 15);
}
{
  const s = slide("Appendix: where to read more", "Paths are relative to the workspace that holds the repositories.");
  table(s, [["Topic", "Path"],
    ["Recording guide, real data, lessons", "aiworker_robot/docs/real_data_pi05.md"],
    ["The runtime skill", "aiworker_robot/docs/vla_bin.md"],
    ["Leader alignment", "robot_teleop/docs/leader_align.md"],
    ["Recorder and exporter", "robot_teleop/robot_teleop/recorder_core.py, tools/export_lerobot.py"],
    ["Server and client", "vlaserve/vlaserve/server.py, client.py"],
    ["Adding a robot", "robot_body/docs/new_robot.md"],
    ["Training scripts", "ft/sg2_aug/ (outside the repositories)"]], 0.6, 1.5, 12.1, [4.0, 8.1], 16);
}
{
  const s = slide("Appendix: words used in this deck", "");
  table(s, [["Term", "Meaning"],
    ["VLA", "model that outputs robot actions from images and an instruction"],
    ["episode", "one demonstration from start to finish"],
    ["action chunk", "a block of future actions predicted at once"],
    ["action expert", "the small part of pi0.5 that generates the actions"],
    ["flow matching", "generating by refining random noise step by step"],
    ["validation loss", "the training error measured on episodes not used to train"],
    ["overfit", "learning the training examples instead of the task"],
    ["augmentation", "random changes of colour and sharpness of training images"]], 0.6, 1.5, 12.1, [3.0, 9.1], 16);
}

(async () => {
  await pres.writeFile({ fileName: OUT });
  if (process.env.THEME_HELPER) {
    const { applyTheme } = require(process.env.THEME_HELPER);
    await applyTheme(OUT, THEME);
  }
  console.log("written", OUT);
})();
