# Fixes in this fork that upstream main still has

A list of the defects fixed here that, as far as I can check, are still present in `GeiserX/gramps-web-toolkit` at `968e12ed`. It is written to be read without any account: every item links to the pull request or commit that fixes it here.

I maintain a fork of this toolkit (`HALCONDEORO/gramps-web-toolkit`) that runs a family-history research operation; it is about 988 commits ahead of this `main`. Each item below is a defect that is **fixed and tested in the fork** and, as far as I can check, **still present here**. This issue is the index: every group will arrive as its own small pull request from `main`, one concern each, with its mutant row, its tests and its `docs/` page, as `CONTRIBUTING.md` asks.

## How the list was made

- Common ancestor: `5bb6c89b`. Since then the fork has **179** `fix`/`perf` commits.
- Each commit was compared with this tree by searching for the lines it introduces: **26** have every one of their lines already here, **47** have some of them (ported in part, or rewritten by a port commit), **104** have none, and **2** have no line that can be compared.
- The list below is the **106** = 104 + 2: the commits with nothing of theirs in this tree, plus the two that cannot be compared. The other 73 are not listed.
- This is a screen, not a proof: your own port commits (`#309`, `#312`, `#316`, the release trains) rewrite lines, so a fix ported that way can still show up as absent. If you point at one that is already here, I will drop it from the list and from the pull requests.
- Nothing here comes from anyone's tree: the items are commit subjects and links only. Fixtures in the pull requests are invented, as `CONTRIBUTING.md` requires.

## The list (106)

### `check` (12)
- fix(check): a person over 100 years old with no death is presumed dead, not possibly living — https://github.com/HALCONDEORO/gramps-web-toolkit/commit/d9608ed2
- fix(check): dup-media compares paths exactly and respects the run scope — https://github.com/HALCONDEORO/gramps-web-toolkit/commit/129734a2
- fix(check): include family evidence in component review (#174) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/174
- fix(check): insight closes a conflict only on an exact closing note and never proposes an impossible date — https://github.com/HALCONDEORO/gramps-web-toolkit/commit/6333036d
- fix(check): keep document reports private by default (#574) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/574
- fix(check): keep unresolved dossier evidence out of the certified queue — https://github.com/HALCONDEORO/gramps-web-toolkit/commit/10cca464
- fix(check): print none for empty diff summaries (#777) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/777
- fix(check): reject negative finding display limits (#776) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/776
- fix(check): report JSON destination errors before summary (#775) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/775
- fix(check): retain ambiguous dossier audit entries — https://github.com/HALCONDEORO/gramps-web-toolkit/commit/265c59c7
- perf(check): index duplicate search by given name too; stable finding order; add an invented large-tree generator — https://github.com/HALCONDEORO/gramps-web-toolkit/commit/128af395
- perf(check): read each homonym birth span once per name group (#763) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/763

### `books` (11)
- fix(books): flag reversed dates before suggesting an image (#599) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/599
- fix(books): match bilingual coverage labels (#604) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/604
- fix(books): merge takes the same logs the other commands read, old ones included (#816) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/816
- fix(books): refuse a file that is not a log of views, naming the file and the line (#813) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/813
- fix(books): reject invalid headers when requiring a catalogue match (#610) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/610
- fix(books): require a book identifier to prove exact coverage (#737) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/737
- fix(books): say what the log knows instead of claiming the book ends at its last landmark (#812) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/812
- fix(books): stop trusting a book span its own readings contradict (#817) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/817
- fix(books): warn about the upper end with the latest date, not the last row (#798) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/798
- fix: align book mutation anchors with extracted helpers — https://github.com/HALCONDEORO/gramps-web-toolkit/commit/1792c2b8
- fix: align book mutation anchors with extracted helpers — https://github.com/HALCONDEORO/gramps-web-toolkit/commit/c39d3386

### `ledger` (9)
- fix(ledger): bind reading interval receipts to their scope (#767) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/767
- fix(ledger): compare export copies on declared fields only (#785) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/785
- fix(ledger): count one sent message per export copy (#783) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/783
- fix(ledger): keep a reviewed handoff when the printed folio is unreadable (#760) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/760
- fix(ledger): keep distinct entries in the same exemplar (#770) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/770
- fix(ledger): preserve body readings without a folio (#772) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/772
- fix(ledger): preserve valid padded message IDs and reject controls (#619) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/619
- fix(ledger): require checked history before rendering archive mail (#764) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/764
- fix(ledger): verify reading intervals and cursor advance (#765) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/765

### `padron` (9)
- fix(padron): do not flag editorial ditto marks as a surname mismatch (#735) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/735
- fix(padron): do not locate folios from editorial markers (#779) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/779
- fix(padron): flag an impossible age without losing a written date (#729) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/729
- fix(padron): give infant ages a search window, never a date (#728) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/728
- fix(padron): keep rows without a household number separate (#727) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/727
- fix(padron): match surnames on whole words only (#734) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/734
- fix(padron): open the marriage window only for a named couple (#732) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/732
- fix(padron): reject malformed TSV without partial output (#725) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/725
- fix(padron): show conflicting household places instead of choosing one (#730) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/730

### `fetch` (8)
- fix(fetch): conservar las vistas de Sarthe al elegir ruta (#742) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/742
- fix(fetch): honor IIIF archive access terms (#688) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/688
- fix(fetch): keep editorial uncertainty as a clue (#601) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/601
- fix(fetch): keep partial Touraine catalogue results honest (#781) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/781
- fix(fetch): preserve Unicode spelling in OCR name excerpts (#780) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/780
- fix(fetch): preserve offline CLI mutation guard and lint locator — https://github.com/HALCONDEORO/gramps-web-toolkit/commit/99436c16
- fix(fetch): recognize current official PARES catalogue host (#673) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/673
- fix(fetch): split notarial planning and integrate variants main — https://github.com/HALCONDEORO/gramps-web-toolkit/commit/9e3eb10e

### `report` (7)
- fix(report): cite the exact event used for an age estimate (#774) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/774
- fix(report): count only visible evidence for the exact parent pair (#608) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/608
- fix(report): keep missing-act hints on reciprocal family links (#616) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/616
- fix(report): only alert on a new daily threshold crossing (#773) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/773
- fix(report): use the written date and warn on unusable rows (#784) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/784
- fix(report): use visible reciprocal evidence for estimated years (#609) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/609
- perf(report): reuse evidence inside each estimated-years row (#636) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/636

### `access` (6)
- fix(access): hold a reading route whose facsimile is forbidden (#761) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/761
- fix(access): isolate temporary facsimile failures (#766) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/766
- fix(access): name the copies of an original that are not ready (#799) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/799
- fix(access): order copies of one original by the share already read (#795) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/795
- fix(access): register the folio queue in the toolkit launcher (#754) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/754
- perf(access): indexa la cobertura por ámbito exacto en ready (#762) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/762

### `apply` (3)
- fix(apply): accept known MediaRef defaults on readback (#661) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/661
- fix(apply): refuse a reversed date range and a year zero (#820) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/820
- fix(apply): stop a citation key that names another provenance (#791) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/791

### `geneanet` (3)
- fix(geneanet): keep export verdicts tied to record IDs (#752) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/752
- fix(geneanet): parse Spanish tree dates and source sections (#749) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/749
- fix(geneanet): read Spanish search result labels in compare (#541) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/541

### `leads` (3)
- fix(leads): distinguish empty direct review from no tree gaps (#743) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/743
- fix(leads): refuse shared family deaths as personal evidence (#757) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/757
- fix(leads): route Chile civil certificates by record type (#655) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/655

### `queue` (3)
- fix(queue): refuse saves that would discard unrecognized TSV data (#759) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/759
- fix(queue): reject negative report limits (#778) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/778
- perf(queue): avoid rewriting idle claims (#687) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/687

### `read` (3)
- fix(read): resolve gwt-read genae --locality names and refuse unknown ones — https://github.com/HALCONDEORO/gramps-web-toolkit/commit/33d0572e
- fix(read): say when the manifest merge could not take the lock (#814) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/814
- fix(read): say why an empty search is empty (#786) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/786

### `acts` (2)
- fix(acts): keep localized unreadable names uncertain (#771) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/771
- fix(acts,cross): use only personal events and structured event types (#750) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/750

### `gedcom` (2)
- fix(gedcom): name the texts the export cuts to fit (#821) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/821
- fix(gedcom): read charset from valid header lines (#748) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/748

### `mailcheck` (2)
- fix(mailcheck): attribute replies only to earlier unambiguous sends (#702) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/702
- fix(mailcheck): reject subject matches to a different known thread (#756) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/756

### `rawstore` (2)
- fix(rawstore): reject invalid manifest entries during verify (#736) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/736
- perf(rawstore): reuse unchanged manifest revisions in batched reads (#640) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/640

### `CHANGELOG.md` (1)
- fix: preserve fork changelog during source-controls composition — https://github.com/HALCONDEORO/gramps-web-toolkit/commit/4bebe669

### `batch` (1)
- fix(batch): preserve blocked pages for review when resuming (#739) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/739

### `book-gaps` (1)
- fix(book-gaps): count the lacunae a unit remark declares as gaps (#796) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/796

### `cli` (1)
- fix(cli): expose all installed tool aliases (#768) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/768

### `core` (1)
- perf(core): load version helpers only when needed (#641) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/641

### `cross` (1)
- fix(cross): keep stable tie reasons and opt-in details (#769) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/769

### `film` (1)
- fix(film): reject unreadable and incomplete Atlas TSV input (#579) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/579

### `french` (1)
- fix(french): parse two historical register formulas (#611) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/611

### `fscache` (1)
- fix(fscache): reject inconsistent or future-dated entries (#726) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/726

### `fulltext` (1)
- fix(fulltext): sweep-js stops on an answer that is not JSON or carries errors (#365) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/365

### `geocode` (1)
- fix(geocode): require exact BAN department evidence (#698) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/698

### `georef` (1)
- fix(georef): respect explicitly recorded provinces (#699) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/699

### `hypothesis` (1)
- fix(hypothesis): refuse blank promotion evidence (#782) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/782

### `importxl` (1)
- fix(importxl): reject repeated or contradictory worksheet references (#733) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/733

### `kinship` (1)
- perf(kinship): read the fan snapshot once (#650) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/650

### `novelty` (1)
- fix(novelty): read quarto in dispensation degrees (#652) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/652

### `poller` (1)
- fix(poller): refuse an explicit sede_days of 0 instead of quietly using 180 (#810) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/810

### `rank` (1)
- fix(rank): preserve uncertain date intervals when scoring candidates (#738) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/738

### `siblings` (1)
- fix(siblings): a recent birth event keeps a person living, whatever an older one says (#805) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/805

### `spanish-poller` (1)
- fix(spanish-poller): refuse a timeout that is not a positive number, and say a config it cannot read in one line (#815) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/815

### `ventanas` (1)
- fix(ventanas): do not read subyear ages as years (#747) — https://github.com/HALCONDEORO/gramps-web-toolkit/pull/747

## Order

Small first, and one package per pull request: `gedcom`, `books`, `book-gaps`, `mailcheck`, `read`, `geocode`, `gate`-adjacent items, then `check`, `report`, `apply`, `ledger`, `padron`, `fetch`, `access` and the rest. Each pull request starts from `main` and stands alone (no stacking), and I will not force-push a branch you are reviewing.
