# Crypto Predictor

A work-in-progress pipeline that collects crypto market and social data, trains a PyTorch LSTM to classify short-term price direction, and (planned) hands the signal to an LLM agent that researches news and acts as an analyst.

> **Status: in progress.** Data pipeline and baseline LSTM are working. The model currently overfits and has only a weak signal; a first experiment adding sentiment features showed no clear improvement (see [Results](#results)). The LangChain analyst agent is not built yet.

## Pipeline

1. **Collect data** – 30-minute candles for BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT from Binance (incremental updates, stored in SQLite). Tweets from a few crypto influencers via the timeline collector.
2. **Score tweets** – sentiment with a Hugging Face model (`ElKulako/cryptobert`), aggregated per 30-minute candle and tested as model features (experiment below).
3. **Build features and labels** – technical indicators and a direction label (below).
4. **Train** – PyTorch LSTM (`forecast_model.py`).
5. **Planned** – when the model signals several consecutive rises, trigger a LangChain agent to search news and judge whether it is worth buying.

## Features

All features are relative / scale-free (no raw price), so they stay comparable across time and symbols:

`dist_ma25`, `ma_spread` (MA7 vs MA25), `RSI` (14), `ATR_percentage` (ATR14 / close), `log_return`, `consecutive_up`, `consecutive_down`

**Sentiment features (experimental):** `tweet_count` and `avg_sentiment` per candle. Each tweet is assigned to the candle it was posted in (timestamp floored to 30 minutes), so a candle only uses tweets from before its close. Candles with no tweets are filled with 0; about 24% of BTC candles have at least one tweet.

## Label

For each candle, look at the next 5 candles and an ATR band of ±1.75 × ATR around the close:

| Label | Meaning |
|---|---|
| `1` | price first breaks the upper band |
| `-1` | price first breaks the lower band (also used if both break in the same candle) |
| `0` | neither band is broken |

## Model setup

- Input: 60 past candles × 7 features (9 when sentiment features are included), sliding window
- LSTM (2 layers, hidden size 64, dropout 0.2) → linear head
- Output: 3-class prediction for each of the next 5 steps
- Loss: cross-entropy; optimizer: Adam (lr 1e-3), batch size 64, gradient clipping 1.0
- Evaluation: **chronological 80/20 split** (no shuffling across the split); feature standardization uses **training-set mean/std only** to avoid data leakage

## Results

All runs use BTCUSDT only, 30 epochs, no early stopping.

### Baselines

The classes are imbalanced (BTCUSDT, chronological 80/20 split):

| | Down (-1) | Flat (0) | Up (1) |
|---|---|---|---|
| Train share | 21.3% | 59.1% | 19.6% |
| Validation share | 21.6% | 57.1% | 21.2% |

| Baseline | Val loss |
|---|---|
| Uniform guess (ln 3) | 1.0986 |
| **Predict the training class proportions, ignoring all features** | **0.9809** |

A model has to beat 0.981 to show that it learned anything from the features. Always predicting "flat" already gives 57.1% accuracy on the validation set.

### Technical-indicator features only

![Training log](docs/training_log.png)

| Epoch | Train loss | Val loss |
|---|---|---|
| 1 | 0.9536 | 0.9733 |
| 3 | 0.9336 | 0.9716 (lowest) |
| 6 | 0.9181 | 0.9727 |
| 10 | 0.8836 | 0.9918 |
| 20 | 0.7437 | 1.1579 |
| 30 | 0.6290 | 1.2978 |

### Experiment: adding sentiment features

![Training log with sentiment features](docs/training_log_sentiment.webp)

| Setup | Best val loss | Epoch 30 (train / val) |
|---|---|---|
| 7 technical features, run 1 | 0.9670 | 0.6300 / 1.3321 |
| 7 technical features, run 2 | 0.9716 | 0.6290 / 1.2978 |
| 9 features (+ `tweet_count`, `avg_sentiment`), run 1 | 0.9715 | 0.5510 / 1.4130 |
| 9 features (+ `tweet_count`, `avg_sentiment`), run 2 (screenshot above) | 0.9692 | 0.5791 / 1.3028 |

**Observations**

- Validation loss is essentially flat for the first ~7 epochs (about 0.971–0.977, lowest around epoch 3), then rises steadily while training loss keeps falling. This is overfitting: the model starts memorising noise in the training set, so training should stop around epoch 3.
- The best validation loss (about 0.972) is only about 0.01 below the 0.981 class-proportion baseline, so the signal learned from these features is weak. This is not surprising for short-horizon crypto prediction.
- Adding sentiment features did **not** give a clear improvement. The best val loss averages about 0.969 for the 7-feature runs and about 0.970 for the 9-feature runs, and repeated runs of the same setup already differ by about 0.003–0.005, so the difference is within run-to-run noise. Overfitting looks similar in both setups (epoch-30 val loss 1.30–1.41).
- Each setup was run twice with unfixed random seeds, so these conclusions are tentative.

## Next steps

- [x] Compare against a class-proportion baseline (done: 0.981)
- [x] First sentiment-feature experiment (no clear improvement)
- [ ] Save the best checkpoint and add early stopping
- [ ] Repeat runs with several fixed random seeds and report mean ± std
- [ ] Report confusion matrix and per-class precision/recall
- [ ] Reduce overfitting (smaller model, more dropout, single-step label)
- [ ] Retry sentiment with `log1p(tweet_count)` and longer rolling windows (e.g. 6 hours)
- [ ] Train on all four symbols and compare
- [ ] Build the LangChain news-analyst agent

## Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

To collect new tweets after the TwitterAPI.io shutdown, put
`TWITTER_PROVIDER=blipbird` and your separate `BLIPBIRD_API_KEY` in the
project's `.env`. Timeline reads are paid per returned post, including rows
before the local cutoff. The first backfill can span several years. Try one
handle and a short `days_back` first. Existing SQLite data is retained.

Unset `TWITTER_PROVIDER` to restore the legacy configuration (service retired):

```
TWITTER_API_KEY=your_key_here
```

```bash
python main.py            # update data, features, tweets, sentiment
python forecast_model.py  # train the LSTM
```

## Disclaimer

This is a learning project, not financial advice.
