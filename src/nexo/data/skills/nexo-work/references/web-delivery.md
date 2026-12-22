# Web delivery: what must be true before a site goes out

Read this only for projects that run in a browser. Take the levels that apply, turn each point into an acceptance criterion or a requirement of kind `nfr`, and drop the rest: a list where half the points do not apply is not read. Say which ones you left out and why.

## Which levels

| The project is | Levels |
|---|---|
| Local, a prototype or a course delivery that is not published | A |
| Published for anyone | A + B, and the rows of C that match |
| Internal, behind a login | A, security and performance from B, and the rows of C that match |

## A. Always blocks

| Point | How to check |
|---|---|
| No secret reaches the browser (keys, tokens, connection strings) | Search the **built** files, not the source; watch the variables the bundler exposes |
| The server validates input and checks permissions, whatever the form does | Send the request without the page, with bad data and as another user |
| Works on a phone: 320 px wide without horizontal scroll, text readable without zoom | Resize the browser, and one real device if there is one |
| Usable with the keyboard alone, with visible focus | Tab through the main task from start to end |
| Every field has a label; every image that carries meaning has alternative text; `lang` is set | An automatic accessibility checker, then read the result |
| Text contrast of at least 4.5:1 (3:1 for large text) | The same checker |
| Empty, loading and error states say what happened and what to do | Force them: no data, no network, a server error |
| No broken links or missing files | A link checker, and the browser's network panel |

An automatic checker finds only part of the accessibility problems: passing it is not the same as being accessible.

## B. If anyone can open it

| Point | How to check |
|---|---|
| HTTPS everywhere, with HTTP redirected | Open the `http://` address |
| Its own title and description per page, favicon, and image and title when shared | Read the served HTML; preview a shared link |
| Unknown addresses show a useful page **and** answer with status 404 | `curl -I <site>/does-not-exist` |
| Fast for real: LCP ≤ 2.5 s, INP ≤ 200 ms, CLS ≤ 0.1 at the 75th percentile | Field data when there is traffic; before that, a lab measurement on a slow phone profile, reported as lab |
| Security headers: a content security policy, `nosniff`, framing control, HSTS once HTTPS is stable | Read the response headers |
| Test and preview versions stay out of search engines | `noindex` or a login. `robots.txt` does not hide a page |
| Someone can see when it breaks and undo the release | Break the staging version on purpose; do the rollback once |

## C. Only if it matches

| If the site | Then |
|---|---|
| Collects personal data | A privacy notice that says what, why, how long and with whom; collect less |
| Sets cookies or trackers that are not needed to work | Consent before they load, and refusing must be as easy as accepting |
| Has a public form | Protection against automated abuse, and rate limits on the server |
| Is large, or has pages nobody links to | A sitemap |
| Has accounts, sales or content from users | Terms, and a way to report content and to delete an account |
| Serves more than one language | `hreflang`, and dates and numbers in each format |

Legal points are a reminder to look into them, not legal advice: they depend on the country.

## D. The user decides

Whether to measure visits and with what (prefer tools without personal data), the main action of each page, the domain name, and whether it is published at all. Publishing, buying a domain and creating accounts always need the user's approval.

## Evidence

Run what can be a command through `nexo work evidence run`. For the rest, the user or you do the check and it is recorded as `manual` with what was seen, on which device and when. "It should be responsive" is not evidence.

Sources: [WCAG 2.2](https://www.w3.org/TR/WCAG22/), [Core Web Vitals](https://web.dev/articles/vitals), [Web Interface Guidelines](https://github.com/vercel-labs/web-interface-guidelines) (MIT; useful for the details of forms, focus and motion).
