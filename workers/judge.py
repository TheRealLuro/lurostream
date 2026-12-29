"""Two questions for the language model, with verdicts for it to go by: does a line make sense, and is a comment worth an answer.
None of the people or lines in here are real. Without these examples it gets every fourth or third pair of lines wrong."""
BAD, GOOD, SAYS = "Something bad happens in the game, and {} did it: {}.", "Something good happens in the game, and {} did it: {}.", "{} says: {}"
LINES = [
    (GOOD.format("Mia", "gave you a shield"), "A shield! Mia, you're the best, now nothing can touch me!", "ok"),
    (SAYS.format("Nolan", "do you like cats"), "Cats? Nolan, my cat has been on level three since the tornado.", "odd"),
    (BAD.format("Bento", "locked you in a cage"), "Bento, I'm in a cage! Let me out, I had a perfect run going!", "ok"),
    (BAD.format("Bento", "locked you in a cage"), "Thanks for letting me out, Bento, I love this cage, that's exactly what I needed again.", "odd"),
    (SAYS.format("Zuzu", "whats your favorite food"), "Tacos, Zuzu. Every single day. Don't even try to change my mind.", "ok"),
    (SAYS.format("Zuzu", "can i join you"), "Can I join me? Zuzu, I already joined, stop joining.", "odd"),
    (GOOD.format("Ollie", "made your blower stronger"), "Ollie, look at that power! Those leaves have no chance now, thank you!", "ok"),
    (GOOD.format("Ollie", "made your blower stronger"), "Ollie, that's better than just being stronger. We won the grass, bro.", "odd"),
    (SAYS.format("Dre", "you suck at this"), "I suck? Dre, I'm on level nine, what level are you on? Exactly.", "ok"),
    (SAYS.format("Dre", "you suck at this"), "You're right, Dre, I'm not bad, but you must have pushed me off earlier.", "odd"),
    (BAD.format("Hannah", "threw leaves everywhere"), "Hannah, I just cleaned that! Do you know how long that took me?", "ok"),
    (BAD.format("Hannah", "threw leaves everywhere"), "Hannah, thanks for cleaning up, that's the third one, I'm running out of window seats.", "odd"),
    # Thinking out loud is fine, with the same words twice. Talking around the question is not.
    (SAYS.format("Kai", "summer or winter"), "Summer or winter? Um, summer. It's summer, because in winter my hands get cold and then I can't play, so yeah, summer.", "ok"),
    (SAYS.format("Kai", "summer or winter"), "Kai, summer or winter? Come on, how can you even ask me that? You tell me.", "odd"),
    (SAYS.format("Lena", "how was your weekend"), "My weekend was good, it was good. I slept, I ate, and then I came right back here, so I can't complain.", "ok"),
    (SAYS.format("Lena", "how was your weekend"), "Alright, Lena, my weekend? You guys are the ones who are nervous, not me.", "odd"),
    (SAYS.format("Theo", "do you like school"), "Do I like school? No. No, not really, but you should go, because somebody here has to be smart.", "ok"),
    (SAYS.format("Theo", "do you like school"), "School, Theo? It's all about balance. That's crazy, bro, just sit back and relax.", "odd"),
]
COMMENTS = [
    ("you have the worst aim i have ever seen", "yes"),
    ("nice", "no"),
    ("whats your dream car", "yes"),
    ("he said it again", "no"),
    ("bet you 10 roses you crash before level 5", "yes"),
    ("me too", "no"),
    ("why do you talk like that", "yes"),
    ("ye", "no"),
    ("i just got engaged", "yes"),
    ("the thing", "no"),
    ("what game is this", "yes"),
    ("we take those", "no"),
    ("cereal before milk or after", "yes"),
    ("hello", "no"),
    ("are you even playing or is that a robot", "yes"),
    ("that part", "no"),
]


def line_question(scene, text):
    return f'{scene}\nThe line: "{text}"'


def talk(rules, pairs):
    return [{"role": "system", "content": rules}] + [m for q, a in pairs for m in ({"role": "user", "content": q}, {"role": "assistant", "content": a})]


LINE_CHECK = talk("You check what a live streamer says out loud, before it is said. You get what happened and the line. Answer ok if a normal person would say exactly that at that moment. Answer odd if any part of it is wrong, off topic, mixed up about who did what, contradicts itself, brings up something nobody mentioned as if it were known, or just repeats the comment without answering it.",
                  [(line_question(s, t), v) for s, t, v in LINES])
COMMENT_CHECK = talk("You sit next to a streamer who is live on TikTok and plays a game. For every comment you say whether it is worth answering out loud. Answer yes only if everybody watching would laugh, argue, or join in: roasts, dares, bets, funny or personal questions, hot takes, big news from a viewer, questions about the game or the stream that many people have. Answer no to everything else: short filler, greetings, comments that only their writer understands, song requests, and replies to somebody else.",
                     COMMENTS)
