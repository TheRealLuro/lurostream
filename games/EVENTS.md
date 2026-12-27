# What the player does about every viewer event

Made by `node games/events.mjs`. Every row is checked against the real game by `tests/events.test.mjs`.
The usual amount is what the app sends when a viewer picks nothing.

## Dropper

| Event | Side | Usual amount | What it does | What the player does |
|---|---|---|---|---|
| Slow Down | helps | 10 (3 to 60, seconds) | The whole game runs at 0.6 speed. | More time to line up: steer gently and pass through the middle. |
| Freeze Obstacles | helps | 8 (3 to 30, seconds) | Obstacles stop turning. | Aim at the gap where it is now, and know when the freeze runs out. |
| Extra Leeway | helps | 15 (5 to 60, seconds) | Edges forgive 0.45 m instead of 0.3 m. | Nothing to change. Tight gaps are safer. |
| Shield | helps | 1 (1 to 5, amount) | Survives one hit for each shield, up to 9. | Play the same. A hit costs a shield, not the drop. |
| Next Level | helps | - | Skips to the next level. | Start fresh: let go, look, steer. |
| Reset Save | helps | - | Stops a Reset Timer. | Carry on from the same place. |
| Speed Up | hinders | 10 (3 to 60, seconds) | The whole game runs at 1.5 speed. | Decide earlier: look at the second obstacle, not only the next. |
| Black Fog | hinders | 8 (3 to 30, seconds) | Hides everything further down. | The numbers still show the obstacles. React to it out loud. |
| Blur | hinders | 6 (2 to 30, seconds) | Blurs the picture. | The numbers stay sharp. |
| Push | hinders | 2 (1 to 3, amount) | Shoves the player 0.3 to 0.95 m a tick in a random direction. | Steer against it at once, then settle back on the gap. |
| Flip Controls | hinders | 8 (3 to 30, seconds) | Left and right are swapped. Up and down are not. | Mirror left and right until it ends, after a moment of surprise. |
| Spin Obstacles Faster | hinders | 10 (3 to 40, seconds) | Obstacles turn twice as fast. | Aim at where the gap will be, counting the seconds left. |
| Wobble Camera | hinders | 8 (3 to 30, seconds) | The view sways up to 18 degrees. | Steering is unchanged, so ignore the sway. |
| Previous Level | hinders | - | Goes back one level. | Start fresh. |
| Restart Level | hinders | - | Back to the top of this level. | Start fresh. |
| Restart Game | hinders | - | Back to level 1. | Start fresh. |
| Reset Timer | hinders | 30 (5 to 300, seconds) | Freezes the game. At zero the run goes back to level 1 unless someone sends Reset Save. | Nothing to steer. Ask chat for a Reset Save. |

## Strimmer

| Event | Side | Usual amount | What it does | What the player does |
|---|---|---|---|---|
| Remove Grass | helps | 10 (1 to 1,000, amount) | Grass vanishes all over the lawn. | Carry on where the grass is thickest. |
| Ride Mower | helps | 12 (1 to 3,600, seconds) | Puts you on a mower: 7.8 m/s and twice the width, but it turns slowly. | Drive long straight strips and turn early. |
| Wider Blade | helps | 7 (1 to 3,600, seconds) | The blade cuts twice as wide. | Leave wider gaps between strips. |
| Triple Strimmer | helps | 7 (1 to 3,600, seconds) | Two more strimmers cut beside you. | Go for thick, open lawn. |
| Speed Boost | helps | 7 (1 to 3,600, seconds) | Walk 1.7 times as fast. | Long straight strips. |
| Robot Mower | helps | 4 (1 to 1,000, amount) | Robots mow on their own. | Work somewhere else on the lawn. |
| Groundskeeper | helps | 5 (1 to 1,000, amount) | A helper cuts grass on their own. | Work somewhere else. |
| Balloon Drop | helps | 20 (1 to 1,000, amount) | Balloons drop and clear circles. | Work somewhere else. |
| Flamethrower | helps | 8 (1 to 1,000, amount) | Burns grass in front of you. | Face thick grass and keep walking. |
| Crop Duster | helps | 15 (1 to 1,000, amount) | A plane clears a strip. | Work somewhere else. |
| Lawn Roller | helps | 30 (1 to 1,000, amount) | A roller flattens a wide strip. | Work somewhere else. |
| Scythe Sweep | helps | 15 (1 to 1,000, amount) | A scythe sweeps round you. | Stay in thick grass. |
| Golf Ball Rain | helps | 12 (1 to 1,000, amount) | Golf balls clear small circles. | Clean up what is left between them. |
| Combine Harvester | helps | 30 (1 to 1,000, amount) | A harvester clears a wide strip. | Work somewhere else. |
| Tornado | helps | 20 (1 to 1,000, amount) | A tornado tears grass out as it wanders. | Work somewhere else. It cannot hurt you. |
| Remove Jail Time | helps | 5 (1 to 3,600, seconds) | Takes seconds off jail. | Get ready to walk. |
| Remove From Jail | helps | - | Opens the jail. | Walk to the nearest thick grass. |
| Reset Game Save | helps | - | Stops a reset, or is kept as a shield for the next one. | Carry on. |
| Add Grass | hinders | 10 (1 to 1,000, amount) | Grass grows back, starting in front of you. | It is right there: cut it straight away. |
| Slow Player | hinders | 7 (1 to 3,600, seconds) | Walk at 0.45 speed. | Stay in thick grass and turn less. |
| Stall Engine | hinders | 4 (1 to 3,600, seconds) | The blade stops. | Walk to the next thick patch, so no time is lost. |
| Sprinklers | hinders | 12 (1 to 1,000, amount) | Sprinklers grow circles of grass. | Cut the rings once they stop. |
| Rain Shower | hinders | 20 (1 to 1,000, amount) | Rain grows grass around the lawn. | Finish the strip, then go to the thickest patch. |
| Seed Drop | hinders | 15 (1 to 1,000, amount) | A plane sows a strip. | Follow the strip behind it. |
| Regrow Trail | hinders | 7 (1 to 3,600, seconds) | Grass grows back behind you. | Walk forward in one long line, then come back for it. |
| Upside Down | hinders | 5 (1 to 3,600, seconds) | The view is upside down. | Steering is unchanged. The numbers are the right way up. |
| Spin Screen | hinders | 5 (1 to 3,600, seconds) | The view turns round and round. | Steering is unchanged. |
| Teleport | hinders | - | Puts you somewhere else on the lawn. | Look round and take the nearest thick grass. |
| Narrow Blade | hinders | 7 (1 to 3,600, seconds) | The blade cuts half as wide. | Keep strips closer together. |
| Reverse Controls | hinders | 5 (1 to 3,600, seconds) | Keys and mouse work backwards. | Swap every direction until it ends, after a moment of surprise. |
| Tall Grass | hinders | 7 (1 to 3,600, seconds) | The grass looks taller. | Nothing changes underneath. |
| Fog Bank | hinders | 7 (1 to 3,600, seconds) | Fog hides the lawn. | The numbers still show the grass. |
| Fertiliser Truck | hinders | 40 (1 to 1,000, amount) | A truck sprays one edge of the lawn. | Cut along that edge. |
| Meteor Garden | hinders | 21 (1 to 1,000, amount) | Seven meteors grow circles of flowers and grass. | Cut the circles one by one, nearest first. |
| Jail | hinders | 10 (1 to 3,600, seconds) | Locks you in a cage 1.75 m wide. | Nothing to cut in there. Turn to face the thickest grass for when it opens. |
| Reset Game Timer | hinders | 30 (1 to 3,600, seconds) | A countdown. At zero all the grass is back unless someone saves it. | Keep cutting and ask chat for a save. |
| Reset Game | hinders | - | All the grass is back, unless there is a shield. | Start again. |

## Leaf Blower

| Event | Side | Usual amount | What it does | What the player does |
|---|---|---|---|---|
| Remove Leaves | helps | 10 (1 to 5,000, amount) | Leaves vanish all over the garden. | Carry on with the biggest pile. |
| Bigger Blower | helps | 7 (1 to 3,600, seconds) | The blower reaches 1.6 times as wide. | Take bigger piles from further back. |
| Leaf Vacuum | helps | 7 (1 to 3,600, seconds) | The blower sucks leaves up for good. | Stop aiming at shredders: walk through the deepest leaves. |
| Faster Shredder | helps | 7 (1 to 3,600, seconds) | Shredders eat faster. | Push as much as possible into the nearest one. |
| Leaf Magnet | helps | 6 (1 to 3,600, seconds) | Shredders pull leaves in. | Blow loose leaves toward the nearest shredder. |
| Speed Boost | helps | 7 (1 to 3,600, seconds) | Walk faster. | Go for a far pile. |
| Gardener | helps | 8 (1 to 5,000, amount) | A helper clears leaves on their own. | Work somewhere else. |
| Robot Vacuum | helps | 6 (1 to 5,000, amount) | Robots clear leaves on their own. | Work somewhere else. |
| Street Sweeper | helps | 25 (1 to 5,000, amount) | A sweeper clears wide strips. | Work somewhere else. |
| Flamethrower | helps | 7 (1 to 3,600, seconds) | The blower burns leaves up for good. | Point it at deep leaves, not at shredders. |
| Extra Shredder | helps | 15 (1 to 3,600, seconds) | One more shredder for a while. | Use it when it is the nearest. |
| Remove Jail Time | helps | 5 (1 to 3,600, seconds) | Takes seconds off jail. | Get ready to walk. |
| Remove From Jail | helps | - | Opens the jail. | Walk to the nearest pile. |
| Reset Game Save | helps | - | Stops a reset, or is kept as a shield. | Carry on. |
| Add Leaves | hinders | 10 (1 to 5,000, amount) | Leaves fall in front of you. | Blow them on toward the shredder. |
| Shake Trees | hinders | 30 (1 to 100, amount) | That share of the trees, nearest first, shakes down extra leaves. | Clear under the nearest tree that has a shredder close by. |
| Grow Tree | hinders | 15 (1 to 5,000, amount) | A tree grows and drops leaves. | Clear round it. |
| Leaf Truck | hinders | 30 (1 to 5,000, amount) | A truck tips out a huge pile. | Take it from the side away from the shredder, a bit at a time. |
| Leaf Plane | hinders | 20 (1 to 5,000, amount) | A plane drops a line of leaves. | Follow the line toward a shredder. |
| Balloon Drop | hinders | 20 (1 to 5,000, amount) | Balloons burst into leaves. | Nearest pile first. |
| Giant Leaf | hinders | 15 (1 to 5,000, amount) | A giant leaf lands and breaks up. | Wait for it to land, then push it on. |
| Leaf Fountain | hinders | 20 (1 to 5,000, amount) | A fountain sprays leaves around it. | Work round the edge until it stops. |
| Leaf Cannon | hinders | 18 (1 to 5,000, amount) | A cannon fires leaves at the garden. | Clear where they land, nearest shredder first. |
| Exploding Pumpkin | hinders | 15 (1 to 5,000, amount) | A pumpkin bursts into leaves. | Clear the ring it leaves. |
| Leaf Monster | hinders | 10 (1 to 5,000, amount) | Leaves from a nearby pile stand up as a monster and walk about, then fall apart. The blower takes it apart sooner. | Face it and keep blowing, with a shredder behind it. |
| Leaf Tornado | hinders | 6 (1 to 3,600, seconds) | Throws piles about near a shredder. | Leave it until it is over, then gather again. |
| Dog | hinders | 6 (1 to 3,600, seconds) | Runs into the pile by the shredder and scatters it. | Push the leaves back in after it goes. |
| Reverse Blower | hinders | 7 (1 to 3,600, seconds) | The blower pulls leaves toward you. | Stand on the shredder's side of the pile and pull. |
| Wind Gust | hinders | 6 (1 to 3,600, seconds) | Wind carries leaves across the garden. | Blow with the wind, not against it. |
| Jam Shredders | hinders | 20 (1 to 100, amount) | Shredders stop until you hold F beside them for 1.4 s. | Go to the nearest jammed one and clear it, or use another. |
| Move Shredder | hinders | - | A shredder moves somewhere else. | Look where the nearest one is now. |
| Stall Blower | hinders | 4 (1 to 3,600, seconds) | The blower stops. | Walk to the far side of the next pile. |
| Smaller Blower | hinders | 7 (1 to 3,600, seconds) | The blower reaches about half as far. | Get closer and take smaller piles. |
| Rain | hinders | 7 (1 to 3,600, seconds) | Wet leaves move less than half as far. | Get close and work near the shredder. |
| Slow Player | hinders | 7 (1 to 3,600, seconds) | Walk slowly. | Stay with the nearest pile. |
| Reverse Controls | hinders | 5 (1 to 3,600, seconds) | Keys and mouse work backwards. | Swap every direction until it ends, after a moment of surprise. |
| Upside Down | hinders | 5 (1 to 3,600, seconds) | The view is upside down. | Steering is unchanged. |
| Spin Screen | hinders | 5 (1 to 3,600, seconds) | The view turns round and round. | Steering is unchanged. |
| Teleport | hinders | - | Puts you somewhere else. | Look round and take the nearest pile. |
| Fog Bank | hinders | 7 (1 to 3,600, seconds) | Fog hides the garden. | The numbers still show the leaves. |
| Jail | hinders | 10 (1 to 3,600, seconds) | Locks you in a cage 1.75 m wide. | Blow what is in reach toward a shredder. |
| Reset Game Timer | hinders | 30 (1 to 3,600, seconds) | A countdown. At zero every leaf is back unless someone saves it. | Keep clearing and ask chat for a save. |
| Reset Game | hinders | - | Every leaf is back, unless there is a shield. | Start again. |
