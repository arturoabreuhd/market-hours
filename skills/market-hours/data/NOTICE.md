# Notice on the data

## What is shipped, and what CC BY 4.0 covers

The data in `data/venues/` is facts compiled by this project: venues, session times, holiday dates, and for each
row the URL of the operator's page, the date it was read, and how it was checked (`check`: `script` = a script found
the relevant text in the page as saved on that date; `manual` = read by a person from a table, chart or colour-coded
calendar, or a row recording what the page does not say). **No text from the operators' pages is shipped.**
`LICENSE-DATA` (CC BY 4.0) applies to this compilation.

Some operators restrict, in their site terms, the commercial collection or reuse of data from their websites (see the
table). Whether those terms reach a compilation of dates and times like this one has not been assessed. This is not
legal advice.

## What the sources' site terms say (read 2026-11-26)

Summary of each site's terms of use on (a) reusing its content and (b) automated access, paraphrased from copies of
the terms pages read on 2026-11-26. "Not addressed" means the page read did not mention it; follow the link for the
full text. The CME, Coinbase, BVL, Hyperliquid and Santiago pages were read in a browser and kept as
extracts of the relevant passages, not in full. This is not legal advice.

| Site | Terms | Reuse of content | Automated access |
|---|---|---|---|
| nyse.com (ICE) | https://www.ice.com/privacy-security-center/terms-of-use | limited licence to view, download and print; commercial reuse restricted | robots, spiders and similar tools prohibited |
| nasdaq.com | https://www.nasdaq.com/legal | personal, non-commercial licence | capturing data or content by automated or manual process prohibited |
| cmegroup.com | https://www.cmegroup.com/files/terms-of-use.pdf | personal, non-commercial use only | robots, scripts and similar tools prohibited without written permission |
| londonstockexchange.com (LSEG) | https://www.lseg.com/en/policies/website-disclaimer | view, print and store individual pages; other reuse restricted | bots, scripts and automation tools prohibited |
| deutsche-boerse.com | https://www.deutsche-boerse.com/dbg-en/meta/intellectual-property-rights-and-rights-of-use | informational use; reproduction needs permission (one personal copy allowed) | not addressed |
| cashmarket.deutsche-boerse.com | https://www.cashmarket.deutsche-boerse.com/cash-en/disclaimer | not addressed (disclaimer only) | not addressed |
| jpx.co.jp | https://www.jpx.co.jp/english/term-of-use/index.html | collection of data or secondary use for commercial purposes prohibited without prior permission or a paid contract | asks users to refrain from automatic retrieval causing high load or high frequency |
| hkex.com.hk | https://www.hkex.com.hk/Global/Exchange/Terms-of-Use?sc_lang=en | view, print and store individual pages; other reuse restricted | text and data mining and web scraping prohibited |
| bmv.com.mx | https://www.bmv.com.mx/en/terms-of-use | no reproduction, for profit or not, without written permission | automatic programs or manual processes to monitor, copy, summarize or extract information prohibited; parsing prohibited |
| bvl.com.pe | https://www.bvl.com.pe/regulacion/terminos-y-condiciones | no commercial reproduction | not addressed |
| bolsadesantiago.com | no terms page found | copyright line only | not addressed |
| kraken.com | https://www.kraken.com/legal/global-terms | content owned by Kraken | scraping, bots and scripts prohibited |
| coinbase.com | https://www.coinbase.com/legal/user_agreement/united_states | no copying or distribution | not addressed |
| binance.com | https://www.binance.com/en/terms | licence limited to using the services | not addressed |
| docs.trade.xyz | https://trade.xyz/terms | content owned by the operator | data mining, robots and scraping prohibited unless permitted |
| hyperliquid.gitbook.io | https://app.hyperliquid.xyz/terms (app terms; the docs link none) | not addressed | only abusive automated use (rate limits, overload) |

None of these sites' `robots.txt` files block the hours and holiday pages for generic crawlers (Santiago has no
usable `robots.txt`).

## How the sources were read

- **When the data was compiled (25 Nov 2026)** each cited page was downloaded once, by script or in a browser, to
  check the rows. The first version of `tools/check_sources.py` (0.1.0) identified itself as a browser
  (`User-Agent: Mozilla/5.0`) and fetched NYSE, Nasdaq, HKEX, LSE, Kraken and trade.xyz pages, whose terms (read the
  next day) forbid automated access.
- **From 0.2.0** the checker identifies itself as `market-hours-source-check` and does **not** fetch the sites whose
  terms forbid automated access (NYSE, Nasdaq, CME, LSEG, HKEX, BMV, Kraken, trade[XYZ]) nor sites that refuse it
  (Santiago, Coinbase, Binance). It lists their pages for a person to open in a browser.
