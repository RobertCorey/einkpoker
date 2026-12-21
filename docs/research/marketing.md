# Go-to-market: a $250 launch built on free channels, a daily hand and a cheap VPS

*Researched 2026-12-20. Prices are in USD as of December 2026 unless noted. Anything marked **(unverified)** came from a single third-party page or from memory and should be checked before money changes hands.*

## The short version

Spend less than half the $250 and keep the rest in reserve. The money that matters goes on a real **.com (~$10.50)**, a **$6/month VPS** that keeps strangers' traffic off the home server (~$36 for six months), a **$10 AI credit float** that will probably go unused, and at most **$50 on one Reddit ad test** in week 5 or 6. Skip Google Ads, Meta, Product Hunt and paid newsletters.

The evidence on how Kindle web apps spread is consistent. They spread when **a user posts a photo of their Kindle running it on r/kindle**, and e-reader and tech blogs then write it up. KindlePlay went that way ([Android Authority](https://www.androidauthority.com/play-old-school-games-on-kindle-browser-3613531)), and ReKindle reached Boing Boing and BGR even though its Product Hunt launch got roughly zero votes. A self-posted MobileRead thread gets about two replies. A Kindle-browser Show HN usually gets 2-12 points. So the plan has three parts. Build the thing people photograph and share: a **daily "hand of the day" puzzle** with a Wordle-style result, plus QR-code invites to private tables. Ask moderators before every post. Make a Show HN about *the engineering of a one-repaint-per-tap game*, not about "a poker app". And keep the name free of "Kindle".

---

## 1. Where Kindle and e-ink people gather, and how to post without being banned

**A gap first.** Reddit returned HTTP 403 to every automated request for subreddit rules (`/about/rules.json`, redlib mirrors), so I could not read any sidebar directly. What follows comes from third-party snapshots and secondary reporting. **Read each sidebar yourself on the day you post.**

| Venue | What I could verify about promotion rules | How to post there |
|---|---|---|
| **r/kindle** | Not verified. Thread Otter hasn't profiled it ([Thread Otter](https://www.threadotter.com/subreddit-rules/kindle)). This is where KindlePlay was found, posted by a *user*, u/spaceuniversal, not the developer. | Modmail first. Then a text post with **your own photo of the Kindle mid-hand**, "I made this, it's free, no signup", and the link in the body or a comment, whichever the rules prefer. |
| **r/eink** | "Promotion is allowed only with moderator permission (or inside designated threads)." Links permitted. Rewarded formats: showcase, guide, news. Snapshot Oct 2026 ([Thread Otter](https://www.threadotter.com/subreddit-rules/eink)). | Modmail, then a showcase post: how the UI was built for slow refresh. |
| **r/ereader** | "The written rules take no clear position, which is NOT permission." Snapshot Oct 2026 ([Thread Otter](https://www.threadotter.com/subreddit-rules/ereader)). | Modmail first. Ask Kobo, Boox and PocketBook owners to test, which is genuinely useful. |
| **r/kindlescribe, r/koreader** | Not found. KOReader users mostly read in KOReader, not the stock browser, so the fit is weaker. | Low priority. r/kindlescribe only if the mods say yes, since the Scribe's big screen makes a nice photo. |
| **r/poker** | Per a March 2025 report, the advertising rule bans promotion of "pppoker/pokerrrr2/upoker club or other 'social poker' clubs" ([PokerListings](https://www.pokerlistings.com/news/jaime-staples-questions-ggpokers-advertisement-technique-on-poker-subreddit)). The sidebar reportedly says "please do not advertise illegal app clubs". | A play-money app could be lumped in with social clubs. **Modmail first.** Lead with the hand-of-the-day puzzle as a discussion post ("what's your play?"), not with the app. |
| **MobileRead** (Amazon Kindle forum) | No current posting guidelines retrieved. The site has separate "Deals and Resources (No Self-Promotion or Affiliate Links)" and "Self-Promotions by Authors and Publishers" forums, and a 2014 rule bans affiliate links ([MobileRead](https://www.mobileread.com/forums/showthread.php?p=2993250)). Hobby game announcements do appear in the main Kindle forum, e.g. the Oct 2026 "calm board & puzzle games for the Kindle browser" thread ([MobileRead](https://www.mobileread.com/forums/showthread.php?p=4617950)). | Fine for a "hobby project, feedback wanted" thread. That precedent got **2 replies**, so treat it as a source of bug reports from odd devices, not as a launch. |
| **Kindle Modding Community Discord** | About **35-39k members**, focused on jailbreaks ([Discord](https://discord.com/servers/kindle-modding-community-1083603487025274911), [discordbotlist](https://discordbotlist.com/servers/kindle)). KindleTweaks has about 5-6k. Channel rules not verified. | Look for a projects or showcase channel and ask a mod. The angle is "no jailbreak needed", which matters to the many readers who won't jailbreak. |
| **Hacker News (Show HN)** | Must be something people "can play with". No sign-up or landing pages ("removing barriers like signups" gets more feedback). "Asking friends to upvote or comment is against HN norms." You must be around to answer comments ([Show HN rules](https://news.ycombinator.com/showhn.html)). | **Guest play with no account is mandatory.** Post once, on a weekday morning US time, and stay in the thread for 3 hours. |
| **Product Hunt** | Free to launch; featuring is editorial and can't be bought; don't ask for upvotes (third-party summaries, e.g. [startupik](https://startupik.com/product-hunt-launch-worth-it/)). | **Skip** (see section 2). |
| **Two Plus Two** | Current rules not retrieved. The forum was sold to owners from a poker-tracking-software company, who said software developers would get free or less restricted marketplace access ([Gambling911](https://www.gambling911.com/node/62480)) **(unverified)**. | Optional. If you go, use a software or home-game subforum, disclose, and modmail first. |
| **Directories and lists** | [eink.link](https://archive.dougbelshaw.com/open-thinkering/introducing-eink-link-my-new-side-project/) (Doug Belshaw's list of e-reader-friendly sites; "feel free to suggest some"). ReKindle's games page (rekindle.ink) links out to Kindle-friendly games. The KindleModding wiki. | Ask each to list you once you're public. It's free and builds a slow trickle of links. |

**A protocol that works everywhere.** Post from your own account with real history; don't create a new one. Say "I made this" in the first line. Say it's free, has no purchases, and needs no signup. Use **your own photo of your own Kindle**; that photo is the whole pitch. Post to one community per day so you can answer every comment. Never cross-post the same text, and never repost a removed thread. Send the modmail 2-3 days ahead: "Solo dev, free play-money poker built for the Kindle browser, no ads, no purchases. May I post a showcase, or is there a thread for this?" Third-party guides agree that most removals of new link posts are automated, and that a polite modmail is the fix ([redship](https://redship.io/blog/reddit-self-promotion-rules)).

## 2. Precedents: what got traction and why

**On Hacker News, e-ink objects win and Kindle web apps mostly don't.** I queried HN's Algolia API on 2026-12-20:

| Show HN | Points / comments | Year |
|---|---|---|
| E-ink frame that hears birds and draws them | 2,391 / 267 | 2026 |
| Trading cards made with e-ink displays | 1,149 / 291 | 2022 |
| *Classic Video Poker* (free browser game, no e-ink) | **578 / 216** | 2023 |
| Tool to read HN on Kindle (ktool, send-to-device) | 393 / 78 | 2022 |
| *A secret poker game you can play on the subway* (not a Show HN) | 301 / 110 | 2025 |
| Low-power Kindle dashboard (kindle-dash) | 284 / 71 | 2021 |
| LastingPaper, desktop app for your e-ink Kindle | 138 / 34 | 2019 |
| **Kindllm, LLM chat optimised for Kindle e-readers** | **91 / 46** | 2024 |
| Inkwell, RSS reader for e-ink | 77 / 14 | 2026 |
| Kindly RSS, self-hostable RSS for e-ink | 12 / 2 | 2025 |
| Browse HN on your Kindle via browser | 9 / 2 | 2022 |
| Inkfeed, RSS reader for Kindle | 4 / 1 | 2026 |
| GPT on your Kindle | 2 / 0 | 2023 |
| pokerpatio.com, play-money poker with private lobbies | 1 / 0 | 2025 |

Three lessons. (1) "X, but on the Kindle browser" is not a hook by itself; most such posts sink. The ones that rose (Kindllm, LastingPaper) were either a surprise use of the device or came with a good write-up. (2) A free, well-made gambling-themed game *can* do well on HN (Classic Video Poker, 578 points), so poker isn't disqualifying. (3) Generic play-money poker is invisible (pokerpatio, 1 point). The HN post should therefore be the engineering story: "a hold'em game for a screen that repaints once a second: no touch events, `<select>` doesn't open, a 636x740 viewport, one form POST per tap, bots that act before the page returns". You already have that material in `kindle-lessons.md`. Lead with a photo of the Kindle.

**On Reddit and in the press, a *user's* post is what spreads it.** KindlePlay (Sudoku, Minesweeper, Hangman; built by a developer named Peter for e-ink, "particularly the Kindle Oasis") became an Android Authority story after **a Reddit user, not the developer, shared it on r/kindle** ([Android Authority](https://www.androidauthority.com/play-old-school-games-on-kindle-browser-3613531)). ReKindle, a web page of tools and games "optimised for the somewhat terrible built-in Kindle browser", launched on Product Hunt on 2025-12-05 with about **0-1 points** and one follower ([Product Hunt](https://www.producthunt.com/products/rekindle-4/launches)). Even so, it reached [Boing Boing](https://premium.boingboing.net/p/rekindle-adds-apps-and-games-to-your) (March 2026) and [BGR](https://bgr.com/2141133/kindle-trick-unlocks-dozens-of-apps-games) as a "little-known trick". I could not find the Reddit threads behind either story, so the exact path is **(unverified)**, but the press framing is always the same: *a secret thing your Kindle can do*. Make sharing effortless for the users who will tell that story.

**Novelty is real but small.** Kevin Lynagh's 2012 Kindle games (sold through Amazon's old store) made **$495.67 lifetime**. He was surprised "at least about 300 people" found them, and many "didn't know the Kindle had games" ([Lynagh](https://kevinlynagh.com/kindle-games/)). Amazon stopped selling Kindle "Active Content" games in 2020 ([Slashdot](https://developers.slashdot.org/story/20/07/05/2319204/amazon-stops-selling-active-content-games-in-kindle-readers-store)), and the browser became usable with firmware 5.16.4 in late 2023 ([Liliputing](https://liliputing.com/amazons-kindle-web-browser-is-actually-usable-now/)). Choice of Games players discovered their library worked in it ([CoG forum](https://forum.choiceofgames.com/t/i-found-out-that-you-can-play-cog-games-on-kindle-e-readers-new-web-browser-its-e-ink-time/155652)). So there is a vacuum, but it's a niche of thousands, not millions. Plan for hundreds of regular players and count that as success.

**Precedent for the format.** The existing research (`play-money-poker.md`) found no poker on e-ink at all. It found that daily one-decision hand puzzles (Cardle, Poker Skill) are a proven slow format, and that async-poker apps stayed tiny (AsyncPoker got 6 votes on Product Hunt). That supports leading with the daily puzzle and solo play against labelled bots, and treating human multiplayer as the extra.

## 3. Paid options within $250

### Ad policy: can a free play-money poker site advertise?

All three platforms treat simulated gambling as a special category, but they differ a lot.

- **Google Ads: certification required. Don't.** Google defines social casino games as "online simulated gambling-style games where there is no opportunity to win something of value". A free play-money poker site is exactly that. Ads are allowed only where "the advertiser holds a Google Ads certification for Social casino games". The US is in Group 1 of the eligible countries. To keep certification you must state the game is "only intended for users over legal gambling age" and that it isn't "offering or promoting real money gambling", hold any local licence "where applicable", disclose in-app purchases, and not use "logos, names, or marks associated with real-money gambling brands". Google calls violations "egregious": suspension comes "without prior warning" and "you will not be allowed to advertise with us again" ([Google Ads policy](https://support.google.com/adspolicy/answer/15132179?hl=en)). From 2026-09-14, certification also requires "good policy health" across all gambling categories ([Google update](https://support.google.com/adspolicy/answer/17199930?hl=en)). The paperwork, plus the risk of a permanent ban on an account tied to your Google identity, isn't worth $50 of clicks.
- **Meta: allowed without written permission, with conditions. Skip anyway.** Social casino ads are allowed if they offer no winnings of money or anything of monetary value, are "targeted to people 18 years or older", and don't run in a list of excluded countries (including India, Indonesia, the Philippines, Singapore, Vietnam and Hong Kong; the US, UK and Canada are fine) ([Meta](https://transparency.meta.com/policies/ad-standards/content-specific-restrictions/social-casino-games)). If players can trade virtual prizes for money, the full gambling policy applies instead, so never allow chip transfers. Meta is allowed, but it can't target "people who use their Kindle's browser", and $50 won't get a campaign out of Meta's learning phase. Skip it.
- **Reddit: probably exempt as a free game. The only paid test worth running.** Reddit's gambling policy requires every gambling advertiser to be "pre-approved and work directly with a Reddit Sales Representative". Its examples include "Social gaming and gambling with others" and "Casino-themed gambling apps". But it exempts "Games that are free and where no money or other items of value are exchanged or at stake" ([Reddit gambling policy](https://business.reddithelp.com/articles/Knowledge/gambling-and-gaming-related-services-policy)). A game with no purchases and no prizes falls under that exemption, but "social gaming" in the examples makes manual review likely. Put "free card game, no purchases, no prizes, 18+" in the ad and on the landing page, and expect a possible rejection.

### Reddit numbers

These come from vendor blogs, not Reddit, so treat them as **(unverified)**. Self-serve minimum about **$5/day**. CPC roughly **$0.50-$4**, median around **$1.25**. CPM **$3.50-$25**, with niche subreddits at the lower end. Community (subreddit) targeting is available ([Stackmatix](https://stackmatix.com/blog/reddit-ads-cost-guide-2026), [Stackmatix minimums](https://www.stackmatix.com/blog/reddit-ads-minimum-spend), [WordStream](https://www.wordstream.com/blog/reddit-advertising-cost)). So **$50 buys about 25-60 clicks**. That's enough to learn whether paid visitors finish a hand, not enough to grow. Run it only after organic posts have shown your activation rate, so there's a baseline to compare against. Target r/kindle, r/ereader, r/kobo, r/eink, r/kindlescribe (and r/poker as a separate ad group if the policy review passes). Use a photo of a Kindle mid-hand as the creative. **Kill it if cost per activated player (one finished hand) exceeds $1.**

### Newsletters and blogs in the e-reader space: too expensive to buy, free to pitch

Good e-Reader's cached rate card lists **sponsored posts at $379** and YouTube packages at **$400** and **$1,600**, prepaid, "we do not provide discounts" ([Good e-Reader](https://goodereader.com/blog/?p=25652)) **(cached; may be outdated)**. That's above the whole budget. Don't buy. Instead, send *news tips*, which cost nothing. Good e-Reader, The eBook Reader blog, Liliputing, and Android Authority's Kaitlyn Cimino (who wrote the KindlePlay piece) all cover Kindle browser tricks. The eBook Reader once published "do not ask for free advertising" ([The eBook Reader](https://blog.the-ebook-reader.com/2014/01/21/do-not-ask-for-free-advertising/)), so pitch it as a story ("a poker room that runs in the Kindle browser, no jailbreak"), with a photo, and only once real people are playing.

## 4. Fixed costs

### Domain

- **.com at Cloudflare Registrar: about $10.44/yr**, at cost, and renewal equals registration (Verisign $10.26 + ICANN $0.18, per [allaboutcookies](https://allaboutcookies.org/cheap-domain-registration); Cloudflare's page confirms at-cost pricing but I didn't see the exact figure, [Cloudflare](https://www.cloudflare.com/products/registrar/)). Porkbun charges **$11.81** for .com ([Porkbun](https://porkbun.com/products/domains)). Your DNS is already on Cloudflare, so buy it there.
- **Cheap TLDs are first-year teasers.** At Porkbun: .xyz $2.04, then **$14.21**; .fun $2.57, then **$31.41**; .games $8.24, then **$30.38**; .cards $2.57, then **$34.50**; .poker $8.24, then **$54.07**; .lol $1.54, then **$26.26**. .app is $8.75, then $14.93 (HTTPS-only, which is fine). None beats .com over two years, and .xyz has a spam reputation with filters and moderators (my opinion, not measured). **Buy the .com.**
- **For the friends phase, use a subdomain of a domain you already own ($0).** Avoid a `.win` or similar domain for a poker site, though: it on a card game reads as gambling spam to Reddit's filters, mail filters and people.

### Naming guidance

- **No "Kindle" in the name, domain, subdomain or social handles.** Amazon's trademark guidelines for its affiliates explicitly prohibit Amazon marks "in any domain name or subdomain name" (examples: `kindlemagazines...`, `kindlewirelessreader.co.uk`) and "in any application, plug-in or other software name" (example: "Kindle Book Shop") ([Amazon Associates trademark guidelines](https://affiliate-program.amazon.com/help/operating/amazonmarks/)). You aren't an affiliate, so this binds you only as a signal, but it shows exactly what Amazon objects to. Amazon's Appstore IP policy adds that a disclaimer saying "unofficial" or "unaffiliated" **does not** cure an infringing name ([Amazon developer IP policy](https://developer.amazon.com/docs/policy-center/intellectual-property.html)). The repo can stay `kindle-poker`; the public brand can't.
- **Descriptive use is fine:** "a poker game that works in your Kindle's web browser" is a truthful statement about compatibility. Don't use Amazon logos, Amazon's product photos, the Kindle wordmark styling, or "for Kindle" as part of the name.
- **Be careful with "E Ink" too.** I believe "E Ink" is a trademark of E Ink Holdings **(unverified)**. Lower-case "e-ink" as a description is common, but it's safer kept out of the name.
- **Avoid real-money poker brands** (WSOP, PokerStars, Zynga) anywhere. Google's policy bans "names, or marks associated with real-money gambling brands" outright.
- Good shapes for a name: e-paper or slow-pace words plus a card word, like *Paper Tables*, *Grayscale Hold'em* or *Slow Table*. (*Inkwell* is taken by an e-ink RSS reader.) Check the USPTO trademark search and the .com before you get attached.

### Hosting: the Pi is $0 marginal, but it shouldn't host strangers

| Option | Cost | Notes |
|---|---|---|
| **Pi behind Cloudflare Tunnel** | ~$0 marginal; already on 24/7 | Fine for friends. See the security argument below. Uptime is tied to the apartment's power and ISP. |
| **DigitalOcean Basic droplet** | **$4/mo** (512 MiB, 10 GiB, 500 GiB transfer) or **$6/mo** (1 GB, 25 GB); per-second billing since 2026-01-01; backups +20% ([DO docs](https://docs.digitalocean.com/products/droplets/details/pricing/), [Activepieces](https://www.activepieces.com/blog/digitalocean-pricing-plans-and-real-costs-in-2026.md)) | **Recommended at $6.** 512 MB is too tight for Python plus SQLite plus headroom during a spike. Prices exclude tax. |
| **Hetzner CX23** | ~€5.99/mo with IPv4 after the June 2026 price rise ([Hetzner](https://docs.hetzner.com/general/infrastructure-and-availability/price-adjustment/)) | Cost-Optimized plans showed a disabled Create button through Sept-Oct 2026 ([bitdoze](https://www.bitdoze.com/hetzner-cloud-cost-optimized-plans/)). **Can't count on getting one.** |
| **Cloudflare Workers + SQLite Durable Objects** | $0 on the free plan (5 GB DO storage, daily limits reset at 00:00 UTC, and over-limit operations **fail with an error**) ([Cloudflare DO limits](https://developers.cloudflare.com/durable-objects/platform/limits), [changelog](https://developers.cloudflare.com/changelog/2025-04-07-durable-objects-free-tier)) | Isolated and free, but it means a rewrite for the Workers runtime. Polling breaks it. One Kindle polling every 6 s makes 600 requests an hour, and against the commonly cited 100k requests/day free cap **(unverified)** that's only about 160 player-hours a day. A good HN day would hit the wall. Paid Workers is ~$5/mo **(unverified)**, so it's no cheaper than a VPS. |

**The security argument for moving off the Pi before the public launch.** The home server also runs core home-network services and holds credentials for other machines. A tunnel closes inbound ports, but it still delivers every stranger's request straight to a process on that box, so one bug in a public multiplayer app would put strangers next to everything else on it. A small VPS with nothing else on it removes that whole class of risk for a few dollars a month.

### Email for login links

- **Resend free tier: 3,000 emails a month, 100 a day, one sending domain**; Pro is $20/mo ([Flexprice](https://flexprice.io/blog/detailed-resend-pricing-guide), [CostBench](https://costbench.com/software/email-api/resend/free-plan/)) **(third-party; confirm at resend.com/pricing)**. SendGrid dropped its free tier ([dev.to](https://dev.to/thiago_alvarez_a7561753aa/resend-vs-sendgrid-2026-sendgrid-killed-its-free-tier-now-what-2gh4)).
- **The 100-a-day cap is the constraint that bites on launch day.** So: **guest play by default**, device pairing by short code for the Kindle (already the plan in `kindle-lessons.md`), and email only for optional account recovery and opt-in "your turn" digests. Don't send transactional mail through the Gmail account behind `notify-email`. It's against the spirit of Gmail's terms, and if it gets flagged you lose your own alerting.

### Cloudflare free tier: what matters here

- Tunnel is free, and WebSockets "are supported on all Cloudflare plans" ([Cloudflare](https://developers.cloudflare.com/support/network/using-cloudflare-with-websockets/)). Cloudflare restarts servers during deploys, which "terminates WebSockets connections", so plain polling (which you already use) is the robust choice.
- On proxied free-plan traffic, a request the origin takes longer than ~100 s to answer returns error 524 (widely documented; **not rechecked**). Keep any long-poll well under that.
- The free-plan terms restrict serving video and large files through the CDN ([Tunnel FAQ](https://developers.cloudflare.com/cloudflare-one/faq/cloudflare-tunnels-faq/index.md)). That's irrelevant to text pages.
- Cloudflare Access (to gate the friends phase) is free for small teams, reportedly up to 50 users **(unverified)**.

## 5. AI costs: tiny in dollars, but keep it rule-based anyway

The cheap-model prices: **Claude Haiku 5.5 at $0.10 input / $0.50 output per million tokens** (Anthropic's model table, cached 2026-11-03). **Gemini 2.5 Flash-Lite at $0.10 / $0.40**, which one Vertex listing marks deprecated from 2026-10-20 ([aggregator](https://anotherwrapper.com/llm-pricing/gemini-2.5-flash-lite)). **GPT-5 nano at about $0.05 / $0.40** (aggregators, **unverified**). For comparison, Haiku 4.5 is $1 / $5.

**Cost per 1,000 hands, worked through.** Assume one bot quip per hand, with ~400 input tokens (persona prompt plus a hand summary; too short to benefit from prompt caching) and ~25 output tokens. On Haiku 5.5 that's 0.4M × $0.10 + 0.025M × $0.50 ≈ **$0.05 per 1,000 hands**. Three quips per hand is about **$0.16**. On Haiku 4.5 it's ~$0.53 and ~$1.60. Even 100,000 hands a month on Haiku 5.5 costs about $5. Dollars aren't the problem.

**Keep it rule-based anyway, for these reasons:**
1. **Latency breaks the design.** "One tap, one repaint" means the server runs the bots and returns the page. A live API call adds 0.5-3 s to every e-ink refresh, and an outage or a key problem breaks the table.
2. **Quality and safety.** A model can produce one off-colour line about gambling or money, which would undercut the "not a casino" positioning that keeps the app on the right side of the ad policies.
3. **Templates suit e-ink.** Canned lines keyed to events (a bad beat, a big pot, a fold streak, the human's tendencies) are short, predictable, and fit the no-scroll page budget.

**The best of both:** use the model *offline, once*. Generate a library of a few thousand lines per bot persona and event, review it, and ship it as static data. The one-off cost is well under $1. Budget a **$10 API credit float** for that and for experiments. Anthropic API credits are prepaid; the minimum purchase is **(unverified)**. Your Claude Code subscription for development is *not* in the $250. If you count it, it would consume the budget in a month or two.

## 6. Retention and virality mechanics that fit

Ranked by expected word-of-mouth per hour of building:

1. **Hand of the day (lead feature).** One spot a day, the same for everyone, one decision (Fold/Call/Raise preset), graded Best to Blunder like Poker Skill and Cardle. Add a plain-text share result such as "Hand 142: Call. Good. Streak 6", copyable from a phone, with a link back. It needs no other players online, so it solves liquidity on day one, and it works for both Kindle readers and r/poker. Show yesterday's answer with a short explanation, so there's a reason to come back.
2. **QR codes on the Kindle.** Nobody types URLs on a Kindle, and nobody can easily move a Kindle screenshot off the device. So every share surface on the Kindle shows a **QR code** that a phone scans: a hand's replay page, a private-table invite, the daily result. A QR code on e-ink is crisp and photogenic. It's also what turns "look at my Kindle" into a link.
3. **Shareable hand pages.** `/h/<id>` is a static text replay of a hand. Add a server-rendered 1200x630 Open Graph image styled like the e-ink table, so links unfurl nicely on Reddit, Discord and iMessage. Bad beats and hero calls against named bots are the screenshots people post.
4. **Private tables by short code.** A 5-character code or QR, and the friend joins **as a guest without an account**. Use a correspondence-style pace (hours per action, plus a "call the clock" option) for friends spread across time zones. This is the only multiplayer that needs no public liquidity.
5. **Named, labelled bot personalities** with consistent styles and canned lines. They give people something to talk about ("the nit bot folded to a min-raise again") while the bots stay honest and labelled.
6. **Status-only progression.** Weekly per-stake leaderboards, titles, badges, and a lifetime "net won" that refills never touch. All of it is cheap, makes people return, and carries no legal risk.
7. **Referrals, but cosmetic only.** A "brought a friend" badge, not chips. Since chips are worthless, a chip bonus is legally fine, but it invites alt-account farming.

**Avoid:** chip gifting or transfers (the chip-dumping channel, and with any money involved they pull Meta's full gambling policy in), invented "players online" counts, push-notification nags, and anything resembling a timed bonus wheel.

## 7. Budget, launch sequence and metrics

### Recommended split of $250

| Line | Amount | Rationale |
|---|---|---|
| .com domain, 1 year, Cloudflare | **$11** | The one thing that makes it real and shareable; renews at cost. |
| VPS, DigitalOcean $6 × 6 months | **$36** | Isolates strangers from the home network. Start it in week 3. Use your own nightly backups instead of DO's +20%. |
| Transactional email (Resend free) | **$0** | Guest play and pairing keep volume under 100/day. |
| AI credit float | **$10** | Offline line generation plus experiments. Probably mostly unspent. |
| Reddit ads test (week 5-6) | **$50 max** | The only paid channel the policy and targeting both allow. Two $25 flights, killed early if cost per activated player > $1. |
| Monitoring | **$0** | An existing self-hosted uptime monitor can email you. |
| Google Ads, Meta, Product Hunt, newsletter sponsorship | **$0** | See "what to skip". |
| **Reserve** | **$143** | Covers year-one hosting after month 6 ($36), the domain renewal, a Resend Pro month if a spike ever needs it ($20), and a second, better-targeted ad flight if the first one works. |

Spend before week 6 is about $107. The reserve is deliberate: the first six weeks tell you whether there's anything worth paying to grow.

### Six-week launch sequence

This assumes a playable solo-vs-bots build exists at week 0. If not, shift everything.

- **Week 1: Friends soft launch (5-10 people).** Use a subdomain you already own, gated by Cloudflare Access or an invite code. Pick the name and buy the .com. Ship the front-page notice (free chips, no monetary value, can't be bought, sold, transferred or redeemed; not real-money gambling; 18+ self-attestation; not affiliated with Amazon) plus Terms and Privacy pages. Turn on the analytics beacon (loads, taps, fit violations) from `kindle-lessons.md`.
- **Week 2: Feedback loop.** Watch the beacon and replay logs. Ask each friend one question: "where did you get stuck?" Fix the top three friction points. Build the hand of the day and the share and QR pages. Recruit two non-Kindle e-readers (a Kobo, a Boox) among friends for browser testing.
- **Week 3: Harden and move.** Move to the VPS. Load-test polling with ~200 simulated clients. Set up nightly off-box backups. Pre-build two weeks of daily hands. Write the build post ("Hold'em for a 1 Hz screen"). Take good photos of the Kindle mid-hand in daylight, and show the QR code.
- **Week 4: First public posts (e-reader communities).** Send modmails to r/kindle, r/eink and r/ereader early in the week. Post the MobileRead "feedback wanted" thread on Monday. Then post to each subreddit that approves, one a day, Tuesday to Thursday. Answer everything. Submit to eink.link and ReKindle's list.
- **Week 5: Show HN plus poker communities.** Post the Show HN (guest play, no signup) with the build write-up linked in your first comment. Run the hand of the day as a discussion post in r/poker only if the mods agree. Send news tips to the e-reader blogs once you can say "N people played this week". If organic activation is known, start the first $25 Reddit flight.
- **Week 6: Measure and decide.** Run the second ad flight or kill it. Retro against the metrics below. Decide whether to keep the VPS beyond month 6, whether to build human tables beyond private ones, and whether to spend any reserve.

### Success metrics (targets are my judgement for a niche hobby app, not benchmarks)

| Metric | Week-6 target | Why |
|---|---|---|
| Activation: visitors who finish one hand | ≥ 40% (Kindle UA), ≥ 25% (all) | Shows the e-ink UI works for strangers. |
| Kindle and e-reader share of players | ≥ 50% | Shows the niche is real, not just desktop curiosity. |
| Daily hand-of-the-day players | 50 (stretch 200) | The habit metric. |
| D7 retention of activated players | ≥ 15% | Hobby-game territory. Below 5% means fix the product, not the marketing. |
| Shares (QR scans plus share-page visits) per 100 weekly players | ≥ 10 | Word-of-mouth engine working or not. |
| Private tables created / completed | 10 / 5 | Is friend multiplayer worth more investment? |
| Paid: cost per activated player | ≤ $1, else stop | Keeps ads honest. |
| Uptime / fit violations | ≥ 99.5% / 0 pages over 720 px on real devices | A broken first impression on e-ink is fatal. |
| Cash spent | ≤ $110 | Proves the plan held. |

### What to skip, and why

- **Google Ads:** certification overhead and a risk of a permanent ban with no warning, for a budget that buys almost nothing.
- **Meta ads:** allowed for 18+, but untargetable for "Kindle browser users" at this budget.
- **Product Hunt:** ReKindle's ~0-point launch and AsyncPoker's 6 votes say this audience isn't there. Its rules on not asking for upvotes also remove the only lever a solo dev has.
- **Paid newsletters and YouTube** ($379-$1,600): pitch them as news instead.
- **Your own Discord server** before you have 100 regulars: an empty server looks dead. Use the existing communities.
- **App stores and wrappers:** the browser *is* the platform, and store review adds a gambling-policy layer.
- **Live LLM table talk:** use pre-generated lines.
- **Novelty TLDs, "Kindle" in the name, and real-money poker branding.**

## 8. Trademark and terms cautions

- **Name:** no "Kindle" (and preferably no "E Ink") in the product name, domain, subdomains or social handles. Amazon's own guidance lists exactly these as prohibited uses, and its developer policy says a disclaimer doesn't fix an infringing name ([Amazon Associates](https://affiliate-program.amazon.com/help/operating/amazonmarks/), [Amazon developer IP](https://developer.amazon.com/docs/policy-center/intellectual-property.html)).
- **No implied endorsement:** don't use Amazon logos, the Kindle wordmark styling, Amazon marketing photos, or phrases like "official" or "for Kindle". Use your own photos of your own device. Put a footer line on every page: "Kindle is a trademark of Amazon.com, Inc. or its affiliates. This site is not affiliated with, sponsored by or endorsed by Amazon." Amazon's Kindle notices use the "Amazon.com, Inc. or its affiliates" wording ([Amazon](https://digprjsurvey.amazon.com/csad/help/node/G200701450)). The disclaimer helps against implied endorsement; it doesn't license the mark.
- **Don't bundle Amazon's fonts.** Referring to the device's own Bookerly via CSS `font-family` is fine. Hosting the font file is not.
- **Play-money terms:** state that chips are free, have no monetary value, and cannot be purchased, sold, transferred or redeemed, "from us or anyone else". Say there are no prizes, and that the site is not real-money gambling. Add the 18+ self-attestation. These lines are what keep the app outside gambling law (see `play-money-poker.md`). They also happen to be what Google's and Meta's policies require, so writing them now keeps the ad options open.
- **Never add:** prizes of any value (even a gift card for a leaderboard), chip sales, chip transfers, or "watch an ad for chips". Each one moves the app from "free game" towards gambling or sweepstakes under the platform policies and under US law.
- **Privacy:** if you collect emails, publish a short privacy policy saying what's stored (email, pairing-token hashes, hand histories, analytics taps) and how to delete it. Resend is a processor, so name it.
- **Bots:** label them in seat names and in an FAQ, and say they never see hidden cards. That's honest, and it's what players praise.

## Verification gaps

- Every subreddit's current rules (Reddit blocked automated access). Read the sidebars and modmail before posting.
- MobileRead's current posting guidelines, Two Plus Two's rules, and the Kindle Discord channel rules.
- Reddit ad CPC/CPM and minimums (vendor blogs only), and whether a free poker game passes Reddit's ad review without a sales rep.
- Exact Cloudflare .com price, the Workers free request cap, the 100-s proxy timeout, and Cloudflare Access's free seat count.
- Resend free-tier limits (third-party only), GPT-5 nano pricing, and Anthropic's minimum credit purchase.
- Good e-Reader's rates (cached page snippet).
- Whether "E Ink" is a registered trademark (I believe it is).
- The Reddit origin stories behind ReKindle's and KindlePlay's press coverage.
