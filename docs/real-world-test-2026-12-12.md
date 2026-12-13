# Real-world test 1 - 12 Dec 2026

First run of Retractless on real, published mining news releases (Canadian rules, no AI provider,
so the 56 judgment rules only show "to review"). Release text was taken from the public web pages
and kept outside the repository. Every "fail" was checked by hand against the release text.

## Releases

| Release | Type | Why chosen |
|---|---|---|
| Nuvau Minerals, 12 Nov 2026 | Drill results | Typical junior release |
| Galantas Gold, 9 Nov 2026 | Drill results | Typical junior release |
| Avanti Gold, Dec 2026 | Drill results + existing resource | Typical junior release |
| AbraSilver, Phase VI program | Drill results, silver-equivalent grades | Company on the OSC refilings list for AgEq disclosure |
| Banyan Gold, 19 May 2026 | Mineral resource estimate | Resource rules |
| Rock Tech Lithium, 20 Feb 2025 | JORC estimate quoted by a Canadian issuer | **Regulator-flagged** (OSC Refilings and Errors List, July 2025 clarification) |

## Result

19 "fail" findings across 6 releases: **3 correct, 16 false alarms.** The regulator's main
point about Rock Tech was **missed**.

| Release | Fails | Correct | False alarms |
|---|---|---|---|
| Nuvau | 2 | 0 | 2 |
| Galantas | 1 | 0 | 1 |
| Avanti | 6 | 1 (resource quoted without an effective date) | 5 |
| AbraSilver | 2 | 0 | 2 |
| Banyan | 5 | 0 | 5 |
| Rock Tech | 3 | 2 (no metal price assumptions; no effective date) - both were added in the company's July 2025 clarification | 1 |

Each release also had 9-15 "to review" items, mostly AI-only rules. Some are useful (Nuvau's
comparison with the Sigma-Lamaque deposits; a headline built on a 0.5 m intercept), but they
can't be scored without an AI provider.

### Rock Tech: what the regulator required vs. what Retractless said

The July 2025 clarification (issued after an OSC review) restated the JORC estimate as a
"historical estimate" under NI 43-101 s.2.4, added its source and effective date, the metal prices
and cut-offs, the work needed to verify it, the "QP has not done sufficient work" caution, and noted
that JORC allows Measured, Indicated and Inferred to be aggregated while NI 43-101 does not.

- Caught: no metal price assumptions (CA-EC-03); no effective date (GEN-DT-01, CA-MR-05 review).
- **Missed: the JORC estimate presented as a current resource (CA-FC-01).** "JORC" appears in a
  different paragraph from the figures; the detector only links a code to figures in the same
  paragraph.
- **Missed: a deposit-wide "600.000 tonnes" lithium carbonate equivalent figure** that adds the
  categories together (also written with a European thousands separator).

## Root causes of the 16 false alarms

| # | Cause | False alarms | Rules |
|---|---|---|---|
| 1 | "exploration targets" meaning drill targets is read as an NI 43-101 exploration target (tonnage/grade) | 4 | CA-ET-02 |
| 2 | Real number formats not parsed: "40.8 million tonnes ("Mt")", "average gold grade of 2.37 grams per tonne", "2.80 M oz … (129.5 M tonnes)" | 4 | CA-MR-04, CA-MR-06 |
| 3 | A future PEA ("anticipated in 2027") treated as PEA results | 2 | CA-PEA-01 |
| 4 | Assay thresholds and lab codes read as drill results ("samples returning >10 g/t", "above 1 g/t", method codes like FA-550 read as hole IDs) | 2 | CA-EX-04 |
| 5 | Lab name in capitals ("MSALABS") not recognised; "ore grade AAS finish" (a lab method) read as the word "ore" | 2 | CA-EX-07, CA-LN-01 |
| 6 | A recovery ("90% gold") read as a grade, so units looked mixed | 1 | GEN-UN-01 |
| 7 | Tables copied from web pages (blank lines between rows, two-row headers) not recognised as drill tables | 1 | CA-EX-03 |

All seven are fixable in the detectors. None needs AI.

## What this means

- In its current state the rule-based checks would **embarrass the product in a demo**: most of what
  it calls "fail" on a well-written release is wrong, and it missed the one real regulator case's
  main issue.
- The good news: the failures are specific, repeatable parsing and trigger problems, not a design flaw.
  Every real release run through it makes it better.
- Next: fix the 7 causes, add these releases as regression cases (stored privately, not in the
  repository), then test 20-30 more releases, including ASX announcements (none tested yet) and more
  regulator-flagged cases.

## Round 2 - after fixes (same day)

All 7 causes were fixed, plus the two Rock Tech misses:
- a foreign-code name (JORC) a few paragraphs away from the figures now counts;
- CA-FC-01 got a rule-based part: it fails unless the estimate is presented as a historical estimate;
- a deposit-wide contained-metal figure without category, tonnage and grade fails CA-MR-04.

On the same 6 releases: **19 fails -> 5 fails, all 5 correct** (Rock Tech 4, Avanti 1). False
alarms 16 -> 0. Rock Tech now gets the regulator's main point (CA-FC-01) and the deposit-wide
lithium carbonate figure (CA-MR-04).

### Three releases not used for the fixes

Auriginal Mining (resource estimate, Oct 2026), Volta (rare earths/gallium drilling), Bullion Gold
(drilling). First run: **10 fails, 1 correct**. New causes, all fixed afterwards:

| Cause | Rules |
|---|---|
| Title-case headlines ("Over 8.4 Metres") not read as intervals | CA-EX-04, GEN-CS-01 |
| Oxides not in the element list (Ga2O3) | CA-EX-04 |
| A gold-equivalent *cut-off* treated as a disclosed equivalent grade | CA-RD-04, CA-RD-05 |
| "10kg of rare earth oxides per tonne" (a grade) read as a quantity | CA-MR-04 |
| "Ore Group" (a company name) read as the word "ore" | CA-LN-01 |
| Headline highlights not repeated in the body, % in text vs g/t in a table, and headline ounces without tonnes treated as contradictions | GEN-CS-01 |
| % in text with g/t in tables treated as mixed units | GEN-UN-01 |
| A second oxide in a resource sentence, and a resource table's cut-off column, read as assay results | CA-EX-07 |

### Final run, all 9 releases

| Release | Fail | Rule-based "to review" | AI-only "to review" |
|---|---|---|---|
| Rock Tech (regulator-flagged) | 4 - all correct | 2 | 8 |
| Avanti | 1 - correct | 1 | 11 |
| Auriginal | 0 | 4 | 19 |
| Galantas | 0 | 2 | 10 |
| Banyan | 0 | 1 | 12 |
| Nuvau, AbraSilver, Bullion, Volta | 0 | 0 | 8-10 each |

**Caveat:** all 9 releases have now been used to tune the parser, so these numbers measure the fixes,
not how it will do on the next release. The unseen batch showed that each new release brings new
formats (1 correct of 10 before fixing). The next honest measurement needs a fresh batch of 20-30
releases that are not looked at before scoring, including ASX announcements and more
regulator-flagged cases. Regression tests for every cause above are in
`backend/tests/unit/test_real_world_regressions.py` (our own wording; no release text is stored).

## Round 3 - fresh blind batch (same day)

22 releases not seen before, run through the code exactly as it stood after round 2 (no AI
provider). Every "fail" was judged by hand against the release text before any code was changed.

**Releases:** 19 Canadian (Aurania, Canadian Copper, Four Nines Gold, Hayasa, F3 Uranium, PPX,
Getty Copper, NexGold, Lithium Africa, Gladiator, Tectonic; PEAs from Avalon, Bonterra and Minnova;
resource estimates from Doubleview, NexMetals and Patriot Nickel; two non-technical controls:
a LaFleur private placement and Kingfisher AGM results) and 3 ASX (Barton Gold: two drilling
updates and a scoping-study launch). The ASX texts are the web copies, which leave out the
JORC Table 1 appendices that the ASX PDF includes.

### Result

55 "fail" findings, plus one crash.

| Verdict | Count |
|---|---|
| Correct | 5 (9%) |
| Debatable - a securities lawyer should decide | 8 |
| Can't tell from the web copy (needs the ASX PDF) | 4 |
| **False alarm** | **38 (69%)** |

- **Crash:** Patriot Nickel's resource table has a row shorter than its header; the table reader
  stops with an index error and no report is produced.
- **Correct:** a historical hole grade quoted with no width (Aurania); a resource quoted in the
  company description with no effective date (Bonterra); figures like "approximately 14,465
  tonnes" and "202,810 ounces" (false precision, Doubleview and Minnova); "world-class" (NexMetals).
- **Debatable:** PEA headlines with NPV/IRR and the PEA caution further down (Avalon, Bonterra,
  Minnova - almost every PEA release is laid out this way); "ore" in a PEA mine plan (Avalon,
  Minnova); a copper-equivalent headline whose individual grades are only in the table (Doubleview);
  ASX previously-reported resources referenced by announcement date rather than effective date
  (Barton, twice).
- **Missed:** Doubleview gives the Inferred tonnage as 503 Mt in the headline and table, 509 Mt in a
  highlight bullet and 504 Mt in the scandium paragraph. Nothing flagged it.
- The two controls: Kingfisher clean; LaFleur got two false QP fails from its company description.

Per release: Canadian 39 fails (5 correct), ASX 16 fails (0 correct). "To review": 22 rule-based
items and 232 judgment checks that need an AI provider or a human reader.

### Causes of the 38 false alarms

| # | Cause | False alarms | Rules |
|---|---|---|---|
| 1 | Widths written in forms the parser misses: "4.00 m interval grading", "13.0-metre interval grading", "was intersected over 1.6 meters", "80.1 meters (262.8ft) of ... mineralization at an average grade of", "39 m drill intercept averaging", "1m sample grading", number words ("four metres"), "U₃O₈" with subscript digits, "true thicknesses are not yet known" | 6 | CA-EX-04 |
| 2 | A mention of historical estimates, reserves or production with no figures treated as disclosing a historical estimate | 5 | CA-HE-07 |
| 3 | Words in boilerplate: "management estimates" in forward-looking statements, "production targets" in the LR 5.19.2 confirmation, "Ore Grade" in an ALS method name, a company-description sentence triggering the QP rules | 7 | CA-LN-02, AU-PT-03, CA-LN-01, CA-QP-01/02 |
| 4 | ASX: Competent Person statements laid out as a table (name / membership / status per row) not recognised, and one prose statement missed; previously-reported resources treated as new; a scoping study that is only starting treated as results; a date in a table title ("(October 2026)") missed | 7 | AU-CP-01, AU-MR-04, AU-SS-01, GEN-DT-01 |
| 5 | Resource and cost tables misread: cost rows read as resource categories; cobalt pounds paired with a CuEq grade; scandium contained tonnes read as ore tonnes | 4 | CA-MR-04, CA-MR-06, GEN-AR-01, GEN-AR-02 |
| 6 | Laboratory named in forms not recognised: "SGS South Africa (Randfontein)", "Whitehorse-based prep facility of ALS", "SRC Geoanalytical Laboratories ... in Saskatoon" | 3 | CA-EX-07 |
| 7 | Laboratory rule applied to releases with no assay results (PEA mined grade, resource cut-off grades, a table title) | 3 | CA-EX-07 |
| 8 | Different scopes read as a contradiction (one deposit vs. two deposits combined) | 1 | GEN-CS-01 |
| 9 | Metal-price rule on a drill release with no estimate or economics | 1 | CA-EC-03 |
| 10 | Dips given in a collar table not found | 1 | CA-EX-03 |

### What this means

- The round-2 numbers (0 false alarms) measured the fixes, not the product. On unseen releases the
  rule-based "fail" list is wrong about 7 times in 10. That is not good enough to show a mining
  company.
- The failures are the same kinds as before - wording and layout the parser hasn't seen - so fixing
  them one batch at a time will keep finding new ones. Fixing the 10 causes is still worth doing, but
  the design also needs to change: a rule should only say "fail" when its evidence is unambiguous, and
  should otherwise say "to review".
- The judgment checks (232 items here) cannot be measured at all without an AI provider.
- ASX can't be scored fairly from web copies; the real announcements are PDFs with the JORC Table 1
  appendices.

## Round 4 - after fixing the round-3 causes (13 Dec 2026)

### What changed

**A rule-based check now says "fail" only when its evidence is clear.** Otherwise it says "to
review" and the finding carries a note explaining why. Three cases are demoted:

1. The rule applied only because of a passing mention: a study named with no results, historical
   estimates mentioned with no tonnage or ounces, or a release whose only technical content is a
   lab or study name.
2. All of the evidence sits in standard legal text (forward-looking statements, exchange
   disclaimers). Facts found only there also no longer trigger rules at all: "cash flow" in a
   risk list is not an economic analysis; "production targets" in an ASX LR 5.19.2 confirmation is
   not a production target.
3. The draft contains wording that suggests the missing item is there in a form the parser can't
   read (rule data, `params.near_miss`): e.g. a named laboratory the parser doesn't know, a
   collar table shown as an image, a Competent Person statement it couldn't fully read.

Plus fixes for the crash and all 10 causes (widths, lab names and places, table layouts, cut-off
grades, scope words, CP statements in table form, previously reported estimates, dates in table
titles). The 503 vs 509 Mt mismatch that was missed is now caught: two figures with the same
category, grade and contained metal but a different tonnage. 52 regression tests in our own
wording are in `backend/tests/unit/test_real_world_round3.py`.

### Result

| Batch | Fails before | Fails after | False alarms after |
|---|---|---|---|
| Round 3 blind batch (22 releases) | 55 + 1 crash | 16 | 0 |
| Rounds 1-2 (9 releases) | 5 | 5 (the same five correct findings) | 0 |

The 16 remaining fails on the round-3 batch:

- **Correct (6):** historical hole grade with no width (Aurania); resource with no effective date
  in the company description (Bonterra); Inferred tonnage given as 503 Mt and 509 Mt with the same
  grade and contained metal (Doubleview - previously missed); false precision (Doubleview,
  Minnova); "world-class" (NexMetals).
- **Debatable (6):** PEA headline results with the caution further down (Avalon, Bonterra,
  Minnova); "ore processing capacity" in a PEA (Avalon); a CuEq headline whose individual grades
  are only in the table (Doubleview); QPs named with their consulting firms but no stated
  relationship to the issuer (Patriot Nickel).
- **Can't tell from the web copy (4):** JORC Table 1 and the width/intercept statement on the two
  Barton drilling updates; the ASX PDFs include appendices the web copies leave out.

"To review" from rule-based checks went from 22 to 33 items on the round-3 batch (9 are demoted
passing-mention cases); 219 judgment checks still need an AI provider or a human reader.

**Caveat, again:** these 22 releases have now been used for tuning, so 0 false alarms here
measures the fixes, not the product. Every earlier round found new formats on unseen releases.
The demotion gate should make the next blind batch much better than round 3, but only a new,
untouched batch can show by how much.

## Round 5 - second blind batch (13 Dec 2026)

27 releases not seen before, run on the code as it stood after round 4 (no AI provider), every
"fail" judged by hand before any change. 22 Canadian on newsfile (drilling, channel/grab/soil
sampling, a visual-only spodumene release, a reserve update from a producer, three resource
updates, a PEA that is only starting, a royalty company reporting a partner's reserves, three
non-technical controls), 3 more Canadian on accessnewswire, and 2 from ASX-listed companies
(Southern Cross Gold, Kincora) - their web copies, not the ASX PDFs.

### Result

62 "fail" findings on 27 releases (no crash).

| Verdict | Count |
|---|---|
| Correct | 5 (8%) |
| Debatable | 12 |
| Can't tell (table only linked) | 1 |
| **False alarm** | **44 (71%)** |

- Correct: intervals with no true-width statement
  (Impact Silver); an AgEq resource with no prices, recoveries or formula (Honey Badger); a CuEq
  formula not given (Panoro); a resource quoted with no effective date (Cabral); "world-class"
  for a district (Kincora).
- Clean: 6 releases, including 2 of the 3 controls. The third control (TruSilver) got 3 false
  fails from a historical head-grade range.
- The clear-evidence gate from round 4 changed little here: most false alarms were confident
  misreads (a footnote digit read as a grade, a table header not understood), not passing mentions
  or boilerplate.

### Causes of the 44 false alarms

| Cause | False alarms |
|---|---|
| Resource/reserve and drill-hole tables and figures misread: "(gpt)" after a unit, "Tonnes (millions)" headers, multi-line headers, tonnage stated in highlights without a category word, categories that are in the table not seen | 8 |
| Grades that are not sample results: a footnote digit next to "g/t Au" in a production table, "cut-off of", reserve and stockpile grades, earlier samples in a visual-only release | 4 |
| Widths and intervals: lab codes read as hole IDs ("Au-GRA21"), "over 10 g/t" as a threshold, "up to 0.51 m of", ", within 5.40 m at", underscored headers (FROM_m, INT_m), soil samples treated as drill intervals | 5 |
| "potential resource expansion / upside / category upgrades" read as a non-CIM category | 4 |
| "ore" in reserve, mine-plan and historic-mine text | 3 |
| Exploration targets: a historical head-grade range read as a target; a headline that only refers to "the Exploration Target"; ranges not read | 4 |
| Metal equivalents: "Ag-Eq" inside an image URL; AuEq contained metal for a neighbour's resource; component grades in brackets not read | 3 |
| A future PEA, or a superseded one, treated as PEA results; a producer's revenue as an economic analysis | 3 |
| "The effective date of the ... is [date]" not read as an effective date | 2 |
| QP names written "Qualified Person Stuart Mills" and "Dr. A. Miller" | 2 |
| Visual estimates: a figure caption about drilling; "visually inspected" / "visible gold" | 2 |
| A laboratory written as "the Impact Global Solutions (IGS) laboratory facility in Montréal" not recognised (first scored as correct by mistake; the local AI check spotted it) | 1 |
| A table column read as a different figure (a contradiction that is not there) | 1 |
| Exploration activity (surveys planned) treated as new results; units given with a conversion in brackets | 2 |

### What this means

- Three blind rounds now show the same thing: on releases it has not seen, the rule-based "fail"
  list is wrong about 7 times in 10. Fixing each batch's causes works for that batch (round 4: 0
  false alarms) but the next batch brings as many new ones. It is not converging fast enough to
  pitch the rule-based "fail" list on its own.
- Most of these false alarms are obvious to a human reader in seconds ("the QP's name is right
  there"). That is what an AI second check is good at, but it has not been tested: there is no API
  key in this environment.
- Without AI, the honest product is a checklist: each requirement shown with the text that
  addresses it, or "not found - please confirm", rather than a list of failures.

**Correction (13 Dec 2026):** the SAGA "no laboratory named" finding was scored correct by mistake
(my search showed only the first matches). The release names its laboratory further down. Round 5
is therefore 5 correct and 44 false alarms of 62. The local AI second check flagged the mistake.

## Checklist mode (13 Dec 2026)

Following round 5, the product now works as a checklist instead of a list of failures:

- **Likely problems**: only from rules proven on unseen real releases (`proven: true` in the rule
  file, with the evidence in `proven_note`), or failures the AI second check confirmed with a
  quote. Proven today: GEN-SF-01 (false precision), CA-LN-02 and AU-LN-01 (promotional terms).
- **To confirm**: every other rule-based failure or doubt, with what was not found and the text
  it looked at.
- **To read**: judgment checks that need a reader (no AI, or the AI could not decide).
- **Found**: requirements the draft addresses, with the sentence that covers each.

The raw rule results are still available (`retractless check --strict`) and are what the rule
fixtures and the evaluation measure.

All 58 releases from rounds 1-5, rules only (no AI):

| | Total | Per release |
|---|---|---|
| Likely problems | 4 - all correct (two false-precision figures, two "world-class") | 0.07 |
| To confirm | 143 | 2.5 |
| To read | 551 | 9.5 |
| Found | 694 | 12 |

**The trade-off:** real issues found by unproven rules are now items to confirm, not problems.
Rock Tech (the regulator case) shows 0 likely problems and 5 items to confirm, which include the
four points the regulator raised. They become likely problems only when the AI second check
confirms them, or once those rules build a track record in the pilot. Whether "found" items are
right (a rule passing when the draft actually lacks something) has not been measured yet.

**Promoting a rule** to proven: its failures on unseen releases were right every time, in at
least two releases, and any false alarm's cause has been fixed. Record the evidence in
`proven_note`. Pilot feedback (QPs marking items right or wrong) is the way to grow this list.
