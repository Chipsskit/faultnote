# Product

## The problem

A nightly Playwright run is red. Twelve tests failed. Before anyone can fix anything, somebody has to answer one question for each failure: **why?**

| Cause | What happened | Who has to act |
| --- | --- | --- |
| Product bug | The app does the wrong thing | The developers of the feature |
| Outdated test | The app changed on purpose, the test did not | The owner of the test |
| Timing | The app is right, but slower than the test waits | The owner of the test, sometimes the backend team |
| Environment | A server, a service, an account or test data is broken | The platform team |

The error message rarely says it. `Timeout 1500ms exceeded, waiting for "Add to cart"` can mean any of the four: the button is gone, has a new name, is late, or the whole shop is down. In this repository's lab, 10 of the 31 different error texts came from more than one cause.

So a person opens the trace, looks at the page, the network calls, the commit and the history of the test, and decides. For every failure, every morning. In a [2024 case study](https://portal.fis.tum.de/en/publications/cost-of-flaky-tests-in-continuous-integration-an-industrial-case-/) of a project with 30 developers, flaky tests took at least 2.5% of productive developer time.

## What FaultNote does

FaultNote does that first look. It collects the same evidence, names one cause, and **quotes the words it is based on**. When the evidence is thin, it says so and asks a person. A person has the last word, and every confirmed cause helps with the next failure.

## Who it is for

**Priya, QA engineer.** Starts her day with the red run. She wants to know which failures need a developer and which are noise, and she will not trust an answer she cannot check in ten seconds.

**Karthik, developer.** Gets a bug report from Priya. He wants the evidence, not a guess, before he stops his work.

**Meera, QA lead.** Decides whether the team may rely on the tool. She asks how often it is wrong, what it costs, and what happens to the team's data.

## The main workflow

1. CI runs the tests. The FaultNote reporter collects each result, and for failures also the page, the console and the network calls.
2. The server removes secrets, groups failures with the same error, and stores the run.
3. Priya opens the run. One dead server is one item, not six.
4. She asks for an explanation and watches the steps live.
5. She sees the cause, the quoted evidence marked in yellow, and a next step.
6. She confirms or corrects it. The confirmed cause becomes memory.

## Features

| Feature | Why it is there |
| --- | --- |
| Reporter and fixture for Playwright (TypeScript) | The evidence has to be collected when the test fails. Later it is gone |
| Grouping by fingerprint | Six tests on one dead server are one problem |
| Secret removal before storing | Test logs contain passwords, tokens and addresses |
| Explanations with checked quotes | An answer without proof saves no time, because somebody has to check it anyway |
| "Needs a person" as an honest answer | A wrong cause can hide a real bug. A question costs a few minutes |
| Search in confirmed failures | Teams see the same failure again and again |
| Questions about the Playwright docs, with sources | The next step after "timing" is usually "how do I wait for this properly?" |
| A page with the measured error rate | Meera's question, answered with numbers |
| A mode without a model | Written rules answer, clearly labelled. The product is useful before anyone buys tokens |

## What it does not do, on purpose

- **It does not repair tests.** A tool that edits assertions can turn a red test green and hide a bug.
- **It does not create tickets.** That comes after people trust the answers.
- **No screenshots or video.** The page snapshot is text, cheap to send and easy to quote.
- **Playwright only.** One framework done well shows more than four done halfway.
- **No accounts for single users.** A project has a key. Single sign-on would be the first thing a real company asks for.

## Similar products

[BrowserStack](https://www.browserstack.com/test-reporting-and-analytics/ai-agents), [TestDino](https://www.testdino.com/blog/ai-native-test-intelligence) and [TestingBot](https://testingbot.com/blog/ai-test-insights) sell failure analysis, and open-source tools exist as well. So the need is real, and the idea is not new. What this project adds is a public answer key, a published error rate, and a comparison with plain rules that anyone can run again.
