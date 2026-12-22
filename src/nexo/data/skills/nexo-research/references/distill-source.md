# Studying a source: repository, course, book

The result is what the user will want to find in a year, in their own vault, explained better than in the source. It is not a summary of each chapter or a copy of the files.

## 1. Decide whether it deserves notes

1. Read the index first: README, table of contents, folder names. For a repository also the license, the last change, and whether it is original material or a list of links.
2. Compare with the vault: `nexo vault context <vault>`, then search the main terms. Write three lists: **new**, **better than what there is**, **already covered**.
3. Choose. Good candidates explain a mechanism, compare options with reasons, show a worked example, or have exercises with a purpose. Reject installation steps, product tours, lists of tools, marketing, content tied to a version, and what the official documentation of the tool explains better.
4. Tell the user what you will take, what you leave out and why, before writing when it means more than three notes. Rejecting a whole source is a good outcome.

## 2. Read for real

Read the chosen parts completely, in the source, including the code. Do not write from the README or from what you already know about the topic. Keep the exact place of everything you may use (`path:line`, chapter, page, minute), and mark:

- what the source **says**, what it **shows** with a result, and what **you** conclude;
- errors, outdated parts, and contradictions with a primary source: verify the claims that matter against the documentation, the specification or the paper, not against another tutorial.

With orchestration, reading and extracting is good work for a cheaper worker (one source or topic each, places cited, no notes in the vault). Choosing, checking and writing stay with you.

## 3. Write by concept, not by source

- A note is about one idea a person would search for ("How a transformer attends"), and merges what several sources say. One note per file of the source is a sign of copying; so are twenty notes of five lines or one of thirty pages. Extend a note that exists before creating another.
- Order: what it is and what problem it solves; how it works, step by step; an example with numbers or a short piece of code written for the note; when not to use it and what goes wrong; how it relates to other notes. Add exercises only when solving them teaches something, with the solution apart.
- Run the code you include, or say that you did not.
- Leave out introductions about how important the topic is, conclusions that repeat, and adjectives without data.

## 4. Credit and license

- One reference note per source in `40-References/`: author, link, license, date read, version or commit for a repository, what was used, and what was rejected.
- Write in your own words. Quote short fragments with their place. Copy code only if the license allows it, and say so next to it: a repository without a license, or with a non-commercial one, gives you ideas and links, not text.
- Every derived note links its reference notes under **Sources**, with the place of each important claim.

## 5. Check before finishing

Open every link. Reread each note as someone who does not know the source: does it stand alone? Is there a sentence that could be removed without losing anything? Do the notes of the batch link to each other and to what was already in the vault?
