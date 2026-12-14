# Triage v3: deterministic rules over brain facts

## Headline: v3 on the held-out 8 (run once)

Accuracy 3/8 = 37.5%. Majority baseline (`bug_not_regression` or `expected`, 3 of 8 each) 3/8 = 37.5%.

| label | ref n | predicted n | correct | precision | recall |
|---|---|---|---|---|---|
| duplicate | 0 | 0 | 0 | n/a | n/a |
| regression | 2 | 0 | 0 | n/a | 0.00 |
| expected | 3 | 0 | 0 | n/a | 0.00 |
| bug_not_regression | 3 | 8 | 3 | 0.38 | 1.00 |

Confusion matrix (rows reference, columns predicted):

| reference | duplicate | regression | expected | bug_not_regression | unparsed |
|---|---|---|---|---|---|
| duplicate | 0 | 0 | 0 | 0 | 0 |
| regression | 0 | 0 | 0 | 2 | 0 |
| expected | 0 | 0 | 0 | 3 | 0 |
| bug_not_regression | 0 | 0 | 0 | 3 | 0 |

Rules that fired: {'default': 8}. Where no rule fires the label is the default, so recall of the default class is high by construction and says nothing.

Caveats: n = 8, so one bug moves accuracy by 12.5 points and per-label recall is noisy (two regressions: one miss moves regression recall by 50 points). The two regression labels are weak: #6316 regressed and was fixed inside one release candidate (no tag was released broken, reported against main), and #6119 is a regression against v0.29.1, not against R1. There is no duplicate item, so duplicate is untested here. No item has a live repro of its own.

47 model calls (2 cached, investigator steps included), 6 live investigations in 3 pairs, 96352 input and 9441 output tokens, 243 s wall, model sonnet.

| bug | reference | v3 | match | rule | facts | live | why |
|---|---|---|---|---|---|---|---|
| [hold-01 #6316](https://github.com/usememos/memos/issues/6316) | regression | bug_not_regression | no | default | none | pair | no rule fired |
| [hold-02 #6119](https://github.com/usememos/memos/issues/6119) | regression | bug_not_regression | no | default | none | not reproducible | no rule fired |
| [hold-03 #6370](https://github.com/usememos/memos/issues/6370) | expected | bug_not_regression | no | default | none | not reproducible | no rule fired |
| [hold-04 #6342](https://github.com/usememos/memos/issues/6342) | expected | bug_not_regression | no | default | none | not reproducible | no rule fired |
| [hold-05 #6407](https://github.com/usememos/memos/issues/6407) | expected | bug_not_regression | no | default | none | not reproducible | no rule fired |
| [hold-06 #6689](https://github.com/usememos/memos/issues/6689) | bug_not_regression | bug_not_regression | yes | default | none | pair | no rule fired |
| [hold-07 #6283](https://github.com/usememos/memos/issues/6283) | bug_not_regression | bug_not_regression | yes | default | none | not reproducible | no rule fired |
| [hold-08 #6139](https://github.com/usememos/memos/issues/6139) | bug_not_regression | bug_not_regression | yes | default | none | pair | no rule fired |

## v1, v2 and v3 on the 21 bugs of eval/bugs.json (all three seen)

All three were run on these same 21. v1 was designed first. v2 and v3 were designed after I had seen v1's results and failures on these bugs, and v3's thresholds were checked against them, so the v2 and v3 numbers here are optimistic and are not a generalisation estimate. The held-out table above is the only unseen number.

| | v1 | v2 | v3 |
|---|---|---|---|
| accuracy | 11/21 = 52.4% | 10/21 = 47.6% | 10/21 = 47.6% |
| majority baseline (always `bug_not_regression`) | 11/21 = 52.4% | 11/21 = 52.4% | 11/21 = 52.4% |

| label | ref n | v1 recall | v1 precision | v2 recall | v2 precision | v3 recall | v3 precision |
|---|---|---|---|---|---|---|---|
| duplicate | 3 | 0.33 | 0.25 | 0.33 | 0.25 | 0.00 | n/a |
| regression | 3 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| expected | 4 | 0.00 | n/a | 0.00 | 0.00 | 0.00 | 0.00 |
| bug_not_regression | 11 | 0.91 | 0.62 | 0.82 | 0.69 | 0.91 | 0.56 |

v3 on the 21: 183 model calls (77 cached, investigator steps included), 30 live investigations in 15 pairs, 320163 input and 52780 output tokens, 753 s wall, model sonnet.

First pass on these 21, before any change (kept in out/triage3_dev_first.json): 2/21 = 9.5%, predicted {'duplicate': 0, 'regression': 9, 'expected': 5, 'bug_not_regression': 7}. It used MIN_TOPIC 2, MIN_DUP_TOPIC 3, no SIDE_MIN, an unpaired static rule and a findings rule, and over-fired on generic words (share, link, attachment). I read its traces, then tightened the thresholds, paired the static rule, dropped the findings rule, kept fix prs out of duplicate, and added the endpoint check to the live goal. The table below is the second pass, still on these seen 21.

| bug | reference | v3 | match | rule | facts | live | why |
|---|---|---|---|---|---|---|---|
| [bug-01 #6131](https://github.com/usememos/memos/issues/6131) | expected | regression | no | regression_live | fact:782,fact:787 | pair | endpoint answered status 200 at R1 and not at R2 |
| [bug-02 #6140](https://github.com/usememos/memos/issues/6140) | duplicate | bug_not_regression | no | default | none | not reproducible | no rule fired |
| [bug-03 #6128](https://github.com/usememos/memos/issues/6128) | bug_not_regression | bug_not_regression | yes | default | none | pair | no rule fired |
| [bug-04 #6268](https://github.com/usememos/memos/issues/6268) | bug_not_regression | bug_not_regression | yes | default | none | not reproducible | no rule fired |
| [bug-05 #6366](https://github.com/usememos/memos/issues/6366) | expected | bug_not_regression | no | default | none | pair | no rule fired |
| [bug-06 #6489](https://github.com/usememos/memos/issues/6489) | bug_not_regression | bug_not_regression | yes | default | none | pair | no rule fired |
| [bug-07 #6573](https://github.com/usememos/memos/issues/6573) | bug_not_regression | expected | no | expected | fact:389,fact:390 | pair | a documented or stated-intent fact matches the reported behaviour |
| [bug-08 #6575](https://github.com/usememos/memos/issues/6575) | bug_not_regression | bug_not_regression | yes | default | none | pair | no rule fired |
| [bug-09 #6605](https://github.com/usememos/memos/issues/6605) | bug_not_regression | bug_not_regression | yes | default | none | pair | no rule fired |
| [bug-10 #6736](https://github.com/usememos/memos/issues/6736) | expected | regression | no | regression_live | fact:871,fact:878 | pair | endpoint answered status 200 at R1 and not at R2 |
| [bug-11 #6503](https://github.com/usememos/memos/issues/6503) | bug_not_regression | bug_not_regression | yes | default | none | pair | no rule fired |
| [bug-12 #6458](https://github.com/usememos/memos/issues/6458) | bug_not_regression | bug_not_regression | yes | default | none | not reproducible | no rule fired |
| [bug-13 #6419](https://github.com/usememos/memos/issues/6419) | regression | bug_not_regression | no | default | none | pair | no rule fired |
| [bug-14 #6399](https://github.com/usememos/memos/issues/6399) | regression | bug_not_regression | no | default | none | not reproducible | no rule fired |
| [bug-15 #6603](https://github.com/usememos/memos/issues/6603) | regression | bug_not_regression | no | default | none | not reproducible | no rule fired |
| [bug-16 #6518](https://github.com/usememos/memos/issues/6518) | duplicate | bug_not_regression | no | default | none | pair | no rule fired |
| [bug-17 #6712](https://github.com/usememos/memos/issues/6712) | duplicate | bug_not_regression | no | default | none | not reproducible | no rule fired |
| [bug-18 #6515](https://github.com/usememos/memos/issues/6515) | expected | bug_not_regression | no | default | none | pair | no rule fired |
| [bug-19 #6495](https://github.com/usememos/memos/issues/6495) | bug_not_regression | bug_not_regression | yes | default | none | pair | no rule fired |
| [bug-20 #6720](https://github.com/usememos/memos/issues/6720) | bug_not_regression | bug_not_regression | yes | default | none | pair | no rule fired |
| [bug-21 #6434](https://github.com/usememos/memos/issues/6434) | bug_not_regression | bug_not_regression | yes | default | none | pair | no rule fired |

Rule order is regression (static fact, then live pair), expected, duplicate, otherwise bug_not_regression. Thresholds: MIN_TOPIC 3, MIN_DUP_TOPIC 4, SIDE_MIN 2, OBJ_MARGIN 1. Full per-bug traces, claims and counters are in out/triage3_report.json.
