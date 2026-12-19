# Speaking script — final presentation

Team YKK  ·  16 slides  ·  about 10:49 at a calm pace, plus pauses.

The same text sits in the speaker notes of `slides.pptx`, one note per slide. This file is
for rehearsing away from PowerPoint. Times are cumulative — they say where you should be by
the end of each slide, not how long to spend reading it.

| | |
|---|---|
| Deck | [slides.pptx](slides.pptx) — present from this one, not the PDF |
| Demo video | [demo.mp4](demo.mp4), 95 seconds, if the live app is not available |
| Backup | `streamlit run app.py` to show the dashboard live |

---

## Introduction

### Slide 1 — Planning maintenance and rebalancing days

*20s · at 0:20*

Good afternoon. We are team YKK - Gauthier, Leo and Thomas.

Our project is about Seoul's public bikes, and about one decision the operator has to make every two weeks.

### Slide 2 — Crews are booked before anyone knows the weather

*40s · at 1:00*

The project in one slide.

Seoul's public bikes: three thousand stations, a hundred thousand rides a day - and that number swings a lot with the weather.

The operator sends out two kinds of crew that want opposite days. Maintenance takes bikes out of service, so it belongs on a quiet day. Rebalancing is needed on a busy one.

But crews are booked two weeks ahead, when nobody knows which days will be quiet.

So the project has two halves: a research question - does the weather actually help? - and then a product built on the answer.

### Slide 3 — Three owners, one repository, every change reviewed

*37s · at 1:37*

Briefly, how we worked - because it shaped the result.

Gauthier owned the data, Leo the models, Thomas the product.

The decision that mattered is at the bottom. In the first week, before downloading anything, we froze the two file formats connecting our three parts, and wrote a generator that produces fake data in those formats.

So Thomas built and tested the whole dashboard before the real data existed. Nobody was ever blocked waiting for anyone else.

Thirty-three issues on GitHub, one per task, all reviewed and closed.

## Part 1 — The research

### Slide 4 — Can weather forecast demand better than seasonality?

*42s · at 2:19*

Part one: the research question, in the dark box.

Does a weather model forecast daily rentals better than the same-weekday, same-month average?

That average is not a straw man - it is what a planner really uses. A Tuesday in December is usually quiet. It is free, and it already captures the season and the weekday.

Below are our four hypotheses. H1 is the question itself; H2 asks which parts of the weather matter; H3 whether it helps every rider equally; H4 whether it works in places it has never seen.

### Slide 5 — The data is open, and the download was the first test

*45s · at 3:04*

What we worked with.

Four and a half years of rentals - a hundred and eighty-five million rides, summed into one number per day, joined to the weather and the Korean holiday calendar.

It is all open data, and we redistribute none of it: the repository downloads from the source, so anyone can reproduce our numbers from nothing.

One decision, on the right: we removed no days. The record flood of 2022 is in there, with four hundred rentals instead of a hundred thousand - because those extremes are exactly what the planner needs right.

Gauthier also caught two real defects in the raw files; one month was silently cut off at Excel's row limit.

### Slide 6 — Five steps turn open files into a 14-day forecast

*48s · at 3:52*

The pipeline, and more importantly how we tested it.

Five steps: collect the open files, clean them to one row per day, build the features, fit the models, feed the dashboard.

The dark box is what I would point at if anyone doubted the result.

We never shuffle the data - we train on the older years and test on the most recent one, because a planner predicts forward in time, not sideways. And nothing is tuned on that test year.

Rule four is our own sanity check: a model given the calendar but no weather should land exactly on the baseline. It does, within half a percent. So any gain really is the weather, not our machinery.

### Slide 7 — H1 — yes, and by a clear margin

*42s · at 4:34*

The answer to H1 is yes.

Three bars, lower is better - this is how wrong each one is on an average day. Top, the naive baseline: copy last week. Middle, in grey, the planner's real rule. Blue, our model with the weather.

It cuts the error by about a fifth against the serious baseline.

The box below answers a question we were asked. We tried two models, and a simple linear one barely helps - because the relationship is not a straight line. Rentals climb as it warms up, then fall back in the heat. The model has to bend.

### Slide 8 — But the planner picks days, not numbers

*40s · at 5:14*

This is the result we care about most.

Average error is a statistician's metric. The planner never reads a number of rentals - they pick days out of a fortnight.

So we measured that. Of the quietest days in each two-week window, the planner's rule finds about a third. Our model finds two thirds. Same for the busy days.

On the thing the business actually does, it is roughly twice as good - a wider margin than the twenty-one percent.

And that is the business intelligence point of the project: we changed what we measured to match the decision.

### Slide 9 — H2, H3, H4 — what drives it and who it helps

*48s · at 6:02*

The other three, quickly.

H2 - which part of the weather matters. We removed each input and re-measured. Temperature and rain carry almost all of it; remove both and the model loses a third of its accuracy. Wind and humidity contribute nothing.

H3 - it does not help everyone equally. It predicts the thirties-to-fifties very well, the twenties much less well, and the twenties are the biggest group of riders.

H4 - train on twenty-four districts, apply it to the twenty-fifth it has never seen, and it still wins in twenty-two cases out of twenty-five.

The bottom box is why we ran the last two at all: they are our only evidence about who this would serve worst.

### Slide 10 — Where it stops working — and we went looking for it

*45s · at 6:47*

Now the finding we are most pleased with, even though it is bad news.

Everything so far used the weather that actually happened. But a planner only has a forecast, and forecasts decay.

Our proposal said we would simulate that by adding noise. We did better: we fetched the forecasts genuinely published at the time - what the weather service really said three or five days ahead - and re-ran the whole evaluation with those.

Blue is our model, grey the baseline. Around day four or five they cross. Beyond that, we are no better than the rule we meant to replace.

So we claim one good week, not fourteen days - and the tool says so on screen.

## Part 2 — Our product

### Slide 11 — A dashboard the planner opens every fortnight

*37s · at 7:24*

That is the research. Part two is what we built with it.

Three views, one model behind all of them: the fourteen-day plan, a what-if, and a replay of the past.

Two design decisions. On the left, we never show a number of bikes - we show an index where a hundred is a typical day, because the planner is comparing days with each other.

On the right, every day also carries an action: below eighty-five send maintenance, above a hundred and fifteen add rebalancing, otherwise business as usual.

### Slide 12 — Use 1 — planning the next fortnight

*42s · at 8:06*

The real tool on real data - the plan for the next two weeks, generated this week.

Each box is a day. The big number is the index: fifty-nine means much quieter than normal. Then the range, then the recommendation.

Reading it takes three seconds. The twenty-fifth and twenty-seventh are the quietest, so that is where maintenance goes.

One honest note, on the right. Late December is deep winter, so the whole fortnight is blue. Our thresholds compare a day against the whole year instead of its own fortnight - the ranking is still right, but the colours are more seasonal than we would like.

### Slide 13 — Use 2 — "what if the forecast is wrong?"

*35s · at 8:41*

The planner's next question is always the same: what if the weather is not what you said?

Two sliders - colder, wetter - and the whole fortnight recalculates in front of you.

Here, six degrees colder with twenty-five millimetres of rain. Three of the fourteen recommendations change, ringed in yellow, each showing what it was before.

That answers something the raw forecast cannot: not what will happen, but how much the plan depends on the forecast being right. The solid days you book now; the fragile ones you watch.

### Slide 14 — Use 3 — "why should I trust it?"

*48s · at 9:29*

The last question a planner asks: why should I trust it?

So we added a replay. Pick any past fortnight; the tool predicts it using only what was known beforehand, then shows what actually happened. Every day gets a tick or a cross.

Here the model called eleven of fourteen days. The planner's rule got nine.

We kept a window where you can watch it fail. On the red days it says a hundred and seventy-eight where reality was a hundred and forty - it ranks the busy days right but reads too high, because ridership has fallen since 2023 and the model has no trend feature. We measured it and wrote it up rather than quietly patching the number.

### Slide 15 — A forecast is not a decision

*45s · at 10:14*

One slide on what makes this business intelligence rather than a weather regression.

A regression gives you a number. This gives a named person a ranked list tied to an action they already have to take.

Who decides: the planner, who keeps the final say - the tool never schedules anyone.

What a wrong call costs: maintenance on a busy day leaves riders at empty docks, a missed rebalancing jams stations at both ends, extra crews on a quiet day are wasted hours.

And because it recommends rather than decides, the right way to judge it is the ranking it offers - which is why our headline is the share of extreme days found, not the average error.

## Closing

### Slide 16 — Weather beats the calendar

*35s · at 10:49*

To close.

The weather does beat the calendar - by a fifth on error, and roughly twice as well on the decision the planner actually makes. But only for the first week, and we would rather say that ourselves than have it found for us.

We delivered what the proposal promised: a pipeline anyone can re-run from open data, a comparison against two baselines, a calendar read at a glance, and a clear answer on what the weather adds.

Thank you - questions welcome, and we can show the dashboard live.

---

## If you are running out of time

Slide 3 (the team) and slide 9 (H2, H3, H4) compress to two sentences each without losing
the argument. Do not cut slide 10 — the four-day limit is the finding that shows we tested
our own claim.

## Numbers you may be asked for that are not on the slides

| | |
|---|---|
| Average error | 16,725 rentals/day, against 21,226 for the baseline |
| Extreme days found | 68% of quiet days and 73% of busy ones, against 36% and 39% |
| Ranking quality | rank correlation 0.86 per fortnight, against 0.45 |
| Uncertainty | the 80% range covers 84% of days |
| Removing weather | +26.5% error; removing temperature and rain only, +33.2% |
| Known bias | reads about 14,000 rentals/day too high — 28% of its total error |

All of these are in [report.md](report.md) and [model_card.md](model_card.md).

