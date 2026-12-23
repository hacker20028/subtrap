# subtrap

**Find the subscriptions hiding in your bank statement.** The free trial that quietly
turned paid. The gym you stopped going to. The price that crept up three times.

```
$ subtrap statement.csv

  subtrap found 6 active subscription(s)

  Adobe                     59.99 monthly   =   719.88/yr  trial turned paid
                         cancel: https://account.adobe.com/plans
  Planet Fitness            24.99 monthly   =   299.88/yr
  Netflix                   17.99 monthly   =   215.88/yr  price went up 15.49 -> 17.99
                         cancel: https://www.netflix.com/cancelplan
  Spotify                   11.99 monthly   =   143.88/yr
  Dropbox                  119.88 yearly    =   119.88/yr
  Apple                      2.99 monthly   =    35.88/yr

  Total: 1,535.28 a year (127.94 a month)
```

## Why

- **Private.** Your statement never leaves your computer. No account, no bank login,
  no server, no dependencies. Read the code; it's a few hundred lines.
- **Works with any bank.** Export CSV, OFX or QFX (or just use the PDF statement) and point
  subtrap at it. It figures out the CSV columns (Date / Posted Date, Amount / Debit+Credit,
  negative or positive charges, `$`, parentheses...).
- **Catches the sneaky stuff:** trials that turned paid, price hikes, the same charge billed twice,
  yearly renewals
  you forgot about, and subscriptions that already stopped.
- **Tells you where to cancel** for common services, and when you're paying twice
  for the same job (Netflix + Hulu + Disney+, Dropbox + Google One...).

## Install

```
pip install git+https://github.com/hacker20028/subtrap
subtrap my-statement.csv            # or several files: subtrap jan.csv feb.csv
subtrap my-statement.csv --json     # for scripts
subtrap my-statement.csv --html report.html   # open it in your browser
subtrap my-statement.csv --ics renewals.ics   # calendar reminder 3 days before each renewal
subtrap my-statement.csv --soon 14  # renewals due in the next 14 days (default 30, 0 hides it)
subtrap statement.ofx next.qfx      # different statement formats can be combined
subtrap december.pdf january.pdf    # PDF statements work too (needs pdftotext, see below)
subtrap my-statement.csv --ignore rent --ignore "car loan"   # leave out things that aren't subscriptions
```

Tip: export **3 or more months**; a year finds the annual renewals too.

OFX/QFX imports read posted bank and card transactions from OFX 1.x SGML or 2.x XML files.
They use the statement's posted date and treat negative amounts as charges; `--dayfirst` and
`--charges-positive` only affect CSV inputs. Currency conversion and investment records are not supported.

PDF statements are read with `pdftotext` from poppler, so subtrap still has no Python dependencies.
Most Linux machines already have it; otherwise `apt install poppler-utils`, `brew install poppler`
or `choco install poppler`. It reads the Debit/Withdrawal/Paid out column (or a single Amount column)
and skips payments, refunds and `CR` lines. Scanned image PDFs and password-protected ones won't work;
unlock it first or export CSV. If yours comes out wrong, post a few lines of `pdftotext -layout`
output with the amounts and names changed in issue #4.

Try it without your own data: `subtrap examples/sample.csv`, or the Indian one: `subtrap examples/sample_hdfc_india.csv`

## Any country, any currency

subtrap reads the CSV your bank gives you, wherever you bank:

- **India:** HDFC, ICICI, SBI, Axis, Kotak style exports work as downloaded, including the account
  details at the top, `Withdrawal Amt.` / `Deposit Amt.` columns, `Dr`/`Cr` markers, `Rs.` and
  ₹1,23,456.78 amounts, and 31/01/26 dates. UPI and NACH narrations are cleaned up, so
  `UPI-NETFLIX-netflixupi@hdfcbank-...` becomes Netflix. Totals print as ₹1,23,456.00.
  Knows JioHotstar, ZEE5, SonyLIV, Swiggy One, Zomato Gold, Times Prime, Cult.fit, Tata Play and more.
- **Europe:** `;` separated files, `12,99 €` and `1.234,56` amounts, `31.01.2026` dates.
- **Everywhere else:** the currency is guessed from the statement (₹ $ € £ ¥ and 25+ codes).
  Force it with `--currency INR`. Day-first dates are detected; `--dayfirst` forces it.

Your bank's file still doesn't load? Post just its header row (no amounts) in
[issue #4](https://github.com/hacker20028/subtrap/issues/4).

## Roadmap

- [ ] More merchants and cancel links (help wanted, it's a one-line PR)
- [x] OFX/QFX files
- [x] PDF statements
- [x] Non-USD currencies and locale date formats out of the box (India first)
- [x] A simple HTML report you can open in a browser
- [x] Reminder file (.ics) before each renewal
- [x] "Coming up" list of renewals due in the next few weeks
- [x] "Duplicate services" warnings (three streaming apps? two cloud drives?)

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). New merchants are the best first PR.

---

Built by Aryan ([@hacker20028](https://github.com/hacker20028)).
MIT licensed.
