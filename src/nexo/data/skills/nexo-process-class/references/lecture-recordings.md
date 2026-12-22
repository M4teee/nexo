# Notes from a recorded lecture

A recording has what slides leave out: the reasoning, the examples on the board, the questions, and what the lecturer stressed. It also has repetition, digressions and transcription errors. The note keeps the first and drops the second.

## 1. Get the transcript

Nexo processes text, not audio. In order of preference:

1. **The transcript that already exists**: the video platform or the meeting tool usually exports `.vtt`, `.srt` or `.txt`. Ask the user for it.
2. **A transcription program on this computer**, if the user already has one (many are based on Whisper). Ask for subtitle output, so that the times are kept.
3. **An online service**: only if the user chooses it. The recording has other people's voices; say that it will be uploaded, and to whom, before anything is sent. Never upload it on your own.

Do not install a transcription program without permission. If there is no transcript, stop here and say what is missing. Check that the user may record or keep the lecture when the course has rules about it; the recording and its transcript stay in the vault.

## 2. Read it with the other sources

- Extract by blocks: `python3 extract.py "<file.vtt>" --pages 1-6` gives the first 30 minutes in five-minute blocks. Process at most six blocks per pass.
- Use the slides or the textbook as the backbone when they exist: one coverage table with the pages **and** the time blocks, each block matched to its slides.
- Without slides, first write the outline of the lecture (topic, start and end time) from the whole transcript, show it to the user, and only then write.

## 3. Correct what the transcription broke

- Technical terms, names and formulas are where transcription fails ("eigen value" as "I can value"). Correct them from the slides, the syllabus or the textbook. If nothing confirms a term, mark it `[unclear, 00:41]`; do not guess.
- Formulas said aloud are ambiguous ("a over b plus c"). Take them from a written source or from checking the result; otherwise mark them.
- "This", "here" and "that term" point to the board. Say what is missing instead of inventing it, and list those times for the user to look at.

## 4. Write

- Write the subject, not the lecture: no "the professor then said". Merge what is repeated, order by concept, and drop logistics (dates and exam announcements go to the user in the report, and to `nexo-calendar` if they use it).
- Keep examples, warnings and answers to students' questions: they are often on the exam. Mark what the lecturer stressed as important, with its time.
- Where the lecture contradicts the slides or the textbook, show both with their sources.
- A block is `done` when its content is in the note, or when the table says why it has none ("break", "administrative").
