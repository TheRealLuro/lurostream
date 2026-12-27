// The plan for every viewer event: what it does, which number shows it, and what the player does about it.
// tests/events.test.mjs sends each one to the real game and checks that the number really moves this way.
// `on` a flag or timer starts, `up`/`down` a number moves, `by` how much of the amount must arrive (x1000),
// `after` events that must come first for this one to matter.
const e = (does, shows, plan, more = {}) => ({ does, shows, plan, ...more });
const timer = (name, does, plan, more) => e(does, ["on", `events.${name}`], plan, more);
const drop = (name, does, plan, more) => e(does, ["on", `events.${name}.on`], plan, more);
const less = (does, plan, more) => e(does, ["down", "progress.tufts_left"], plan, { by: 0.95, ...more });
const more = (does, plan, o) => e(does, ["up", "progress.tufts_left"], plan, { by: 0.95, after: [["Remove Grass", 300]], ...o });
const leaves = (does, plan, o) => e(does, ["up", "progress.leaves_left"], plan, { by: 0.95, ...o });
const fewer = (does, plan, o) => e(does, ["down", "progress.leaves_left"], plan, { by: 0.95, ...o });

export const PLAN = {
  dropper: {
    "Slow Down": drop("slow_down", "The whole game runs at 0.6 speed.", "More time to line up: steer gently and pass through the middle."),
    "Freeze Obstacles": drop("freeze_obstacles", "Obstacles stop turning.", "Aim at the gap where it is now, and know when the freeze runs out."),
    "Extra Leeway": drop("extra_leeway", "Edges forgive 0.45 m instead of 0.3 m.", "Nothing to change. Tight gaps are safer."),
    "Shield": e("Survives one hit for each shield, up to 9.", ["up", "shields"], "Play the same. A hit costs a shield, not the drop."),
    "Next Level": e("Skips to the next level.", ["up", "level"], "Start fresh: let go, look, steer.", { after: [] }),
    "Reset Save": e("Stops a Reset Timer.", ["off", "reset_in"], "Carry on from the same place.", { after: [["Reset Timer", 20]] }),
    "Speed Up": drop("speed_up", "The whole game runs at 1.5 speed.", "Decide earlier: look at the second obstacle, not only the next."),
    "Black Fog": drop("black_fog", "Hides everything further down.", "The numbers still show the obstacles. React to it out loud."),
    "Blur": drop("blur", "Blurs the picture.", "The numbers stay sharp."),
    "Push": e("Shoves the player 0.3 to 0.95 m a tick in a random direction.", ["jump", "speed.sideways", 2], "Steer against it at once, then settle back on the gap."),
    "Flip Controls": drop("flip_controls", "Left and right are swapped. Up and down are not.", "Mirror left and right until it ends, after a moment of surprise."),
    "Spin Obstacles Faster": drop("spin_faster", "Obstacles turn twice as fast.", "Aim at where the gap will be, counting the seconds left."),
    "Wobble Camera": drop("wobble_camera", "The view sways up to 18 degrees.", "Steering is unchanged, so ignore the sway."),
    "Previous Level": e("Goes back one level.", ["down", "level"], "Start fresh."),
    "Restart Level": e("Back to the top of this level.", ["up", "progress.metres_left"], "Start fresh."),
    "Restart Game": e("Back to level 1.", ["down", "level"], "Start fresh."),
    "Reset Timer": e("Freezes the game. At zero the run goes back to level 1 unless someone sends Reset Save.", ["on", "reset_in"], "Nothing to steer. Ask chat for a Reset Save."),
  },
  strimmer: {
    "Remove Grass": less("Grass vanishes all over the lawn.", "Carry on where the grass is thickest."),
    "Ride Mower": e("Puts you on a mower: 7.8 m/s and twice the width, but it turns slowly.", ["on", "machine.riding"], "Drive long straight strips and turn early."),
    "Wider Blade": timer("wide", "The blade cuts twice as wide.", "Leave wider gaps between strips."),
    "Triple Strimmer": timer("triple", "Two more strimmers cut beside you.", "Go for thick, open lawn."),
    "Speed Boost": timer("fast", "Walk 1.7 times as fast.", "Long straight strips."),
    "Robot Mower": less("Robots mow on their own.", "Work somewhere else on the lawn."),
    "Groundskeeper": less("A helper cuts grass on their own.", "Work somewhere else."),
    "Balloon Drop": less("Balloons drop and clear circles.", "Work somewhere else."),
    "Flamethrower": less("Burns grass in front of you.", "Face thick grass and keep walking."),
    "Crop Duster": less("A plane clears a strip.", "Work somewhere else."),
    "Lawn Roller": less("A roller flattens a wide strip.", "Work somewhere else."),
    "Scythe Sweep": less("A scythe sweeps round you.", "Stay in thick grass."),
    "Golf Ball Rain": less("Golf balls clear small circles.", "Clean up what is left between them."),
    "Combine Harvester": less("A harvester clears a wide strip.", "Work somewhere else."),
    "Tornado": less("A tornado tears grass out as it wanders.", "Work somewhere else. It cannot hurt you."),
    "Remove Jail Time": e("Takes seconds off jail.", ["down", "jail_seconds"], "Get ready to walk.", { after: [["Jail", 20]] }),
    "Remove From Jail": e("Opens the jail.", ["off", "jail_seconds"], "Walk to the nearest thick grass.", { after: [["Jail", 20]] }),
    "Reset Game Save": e("Stops a reset, or is kept as a shield for the next one.", ["up", "shields"], "Carry on."),
    "Add Grass": more("Grass grows back, starting in front of you.", "It is right there: cut it straight away."),
    "Slow Player": timer("slow", "Walk at 0.45 speed.", "Stay in thick grass and turn less."),
    "Stall Engine": timer("stall", "The blade stops.", "Walk to the next thick patch, so no time is lost."),
    "Sprinklers": more("Sprinklers grow circles of grass.", "Cut the rings once they stop."),
    "Rain Shower": more("Rain grows grass around the lawn.", "Finish the strip, then go to the thickest patch."),
    "Seed Drop": more("A plane sows a strip.", "Follow the strip behind it."),
    "Regrow Trail": e("Grass grows back behind you.", ["on", "events.trail"], "Walk forward in one long line, then come back for it."),
    "Upside Down": timer("flip", "The view is upside down.", "Steering is unchanged. The numbers are the right way up."),
    "Spin Screen": timer("spin", "The view turns round and round.", "Steering is unchanged."),
    "Teleport": e("Puts you somewhere else on the lawn.", ["move", "position"], "Look round and take the nearest thick grass."),
    "Narrow Blade": timer("narrow", "The blade cuts half as wide.", "Keep strips closer together."),
    "Reverse Controls": timer("reverse", "Keys and mouse work backwards.", "Swap every direction until it ends, after a moment of surprise."),
    "Tall Grass": timer("tall", "The grass looks taller.", "Nothing changes underneath."),
    "Fog Bank": timer("fog", "Fog hides the lawn.", "The numbers still show the grass."),
    "Fertiliser Truck": more("A truck sprays one edge of the lawn.", "Cut along that edge."),
    "Meteor Garden": more("Seven meteors grow circles of flowers and grass.", "Cut the circles one by one, nearest first."),
    "Jail": e("Locks you in a cage 1.75 m wide.", ["on", "jail_seconds"], "Nothing to cut in there. Turn to face the thickest grass for when it opens."),
    "Reset Game Timer": e("A countdown. At zero all the grass is back unless someone saves it.", ["on", "reset_in"], "Keep cutting and ask chat for a save."),
    "Reset Game": e("All the grass is back, unless there is a shield.", ["up", "progress.tufts_left"], "Start again.", { after: [["Remove Grass", 300]] }),
  },
  "leaf-blower": {
    "Remove Leaves": fewer("Leaves vanish all over the garden.", "Carry on with the biggest pile."),
    "Bigger Blower": timer("big", "The blower reaches 1.6 times as wide.", "Take bigger piles from further back."),
    "Leaf Vacuum": timer("vacuum", "The blower sucks leaves up for good.", "Stop aiming at shredders: walk through the deepest leaves."),
    "Faster Shredder": timer("quick", "Shredders eat faster.", "Push as much as possible into the nearest one."),
    "Leaf Magnet": timer("magnet", "Shredders pull leaves in.", "Blow loose leaves toward the nearest shredder."),
    "Speed Boost": timer("fast", "Walk faster.", "Go for a far pile."),
    "Gardener": fewer("A helper clears leaves on their own.", "Work somewhere else."),
    "Robot Vacuum": fewer("Robots clear leaves on their own.", "Work somewhere else."),
    "Street Sweeper": fewer("A sweeper clears wide strips.", "Work somewhere else."),
    "Flamethrower": timer("flame", "The blower burns leaves up for good.", "Point it at deep leaves, not at shredders."),
    "Extra Shredder": e("One more shredder for a while.", ["more", "shredders"], "Use it when it is the nearest."),
    "Remove Jail Time": e("Takes seconds off jail.", ["down", "jail_seconds"], "Get ready to walk.", { after: [["Jail", 20]] }),
    "Remove From Jail": e("Opens the jail.", ["off", "jail_seconds"], "Walk to the nearest pile.", { after: [["Jail", 20]] }),
    "Reset Game Save": e("Stops a reset, or is kept as a shield.", ["up", "shields"], "Carry on."),
    "Add Leaves": leaves("Leaves fall in front of you.", "Blow them on toward the shredder."),
    "Shake Trees": e("That share of the trees, nearest first, shakes down extra leaves.", ["up", "progress.leaves_left"], "Clear under the nearest tree that has a shredder close by."),
    "Grow Tree": leaves("A tree grows and drops leaves.", "Clear round it."),
    "Leaf Truck": leaves("A truck tips out a huge pile.", "Take it from the side away from the shredder, a bit at a time."),
    "Leaf Plane": leaves("A plane drops a line of leaves.", "Follow the line toward a shredder."),
    "Balloon Drop": leaves("Balloons burst into leaves.", "Nearest pile first."),
    "Giant Leaf": leaves("A giant leaf lands and breaks up.", "Wait for it to land, then push it on."),
    "Leaf Fountain": leaves("A fountain sprays leaves around it.", "Work round the edge until it stops."),
    "Leaf Cannon": leaves("A cannon fires leaves at the garden.", "Clear where they land, nearest shredder first."),
    "Exploding Pumpkin": leaves("A pumpkin bursts into leaves.", "Clear the ring it leaves."),
    "Leaf Monster": e("Leaves from a nearby pile stand up as a monster and walk about, then fall apart. The blower takes it apart sooner.", ["up", "progress.in_the_air"], "Face it and keep blowing, with a shredder behind it."),
    "Leaf Tornado": e("Throws piles about near a shredder.", ["visitor"], "Leave it until it is over, then gather again."),
    "Dog": e("Runs into the pile by the shredder and scatters it.", ["visitor"], "Push the leaves back in after it goes."),
    "Reverse Blower": timer("suck", "The blower pulls leaves toward you.", "Stand on the shredder's side of the pile and pull."),
    "Wind Gust": timer("wind", "Wind carries leaves across the garden.", "Blow with the wind, not against it."),
    "Jam Shredders": e("Shredders stop until you hold F beside them for 1.4 s.", ["jam", "shredders"], "Go to the nearest jammed one and clear it, or use another."),
    "Move Shredder": e("A shredder moves somewhere else.", ["moved", "shredders"], "Look where the nearest one is now."),
    "Stall Blower": timer("stall", "The blower stops.", "Walk to the far side of the next pile."),
    "Smaller Blower": timer("small", "The blower reaches about half as far.", "Get closer and take smaller piles."),
    "Rain": timer("rain", "Wet leaves move less than half as far.", "Get close and work near the shredder."),
    "Slow Player": timer("slow", "Walk slowly.", "Stay with the nearest pile."),
    "Reverse Controls": timer("reverse", "Keys and mouse work backwards.", "Swap every direction until it ends, after a moment of surprise."),
    "Upside Down": timer("flip", "The view is upside down.", "Steering is unchanged."),
    "Spin Screen": timer("spin", "The view turns round and round.", "Steering is unchanged."),
    "Teleport": e("Puts you somewhere else.", ["move", "position"], "Look round and take the nearest pile."),
    "Fog Bank": timer("fog", "Fog hides the garden.", "The numbers still show the leaves."),
    "Jail": e("Locks you in a cage 1.75 m wide.", ["on", "jail_seconds"], "Blow what is in reach toward a shredder."),
    "Reset Game Timer": e("A countdown. At zero every leaf is back unless someone saves it.", ["on", "reset_in"], "Keep clearing and ask chat for a save."),
    "Reset Game": e("Every leaf is back, unless there is a shield.", ["up", "progress.leaves_left"], "Start again.", { after: [["Remove Leaves", 300]] }),
  },
};

// `node games/events.mjs` writes the plan out as a page to read.
if (globalThis.process?.argv[1]?.replaceAll("\\", "/").endsWith("games/events.mjs")) {
  const { EVENTS } = await import("./play/viewers.mjs"), titles = { dropper: "Dropper", strimmer: "Strimmer", "leaf-blower": "Leaf Blower" };
  const lines = ["# What the player does about every viewer event", "", "Made by `node games/events.mjs`. Every row is checked against the real game by `tests/events.test.mjs`.", "The usual amount is what the app sends when a viewer picks nothing.", ""];
  for (const [game, plan] of Object.entries(PLAN)) {
    lines.push(`## ${titles[game]}`, "", "| Event | Side | Usual amount | What it does | What the player does |", "|---|---|---|---|---|");
    for (const e of EVENTS[game]) lines.push(`| ${e.gift} | ${e.kind === "help" ? "helps" : "hinders"} | ${e.unit === "none" ? "-" : `${e.usual.toLocaleString("en")} (${e.least} to ${e.most.toLocaleString("en")}, ${e.unit})`} | ${plan[e.gift].does} | ${plan[e.gift].plan} |`);
    lines.push("");
  }
  (await import("node:fs")).writeFileSync(new URL("./EVENTS.md", import.meta.url), lines.join("\n"));
}
