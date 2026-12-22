# Training on MetaCentrum

How `python -m experiments train` runs on MetaCentrum's GPU nodes. The scripts
are in `scripts/metacentrum/`; only public corpora and synthetic data go
there, never real documents.

## How it works

You log in to a **frontend** (`skirit.metacentrum.cz`) and never compute
there. A **job** asks the PBS scheduler for a GPU, CPUs, memory, local scratch
disk and a time limit; PBS starts it on a free GPU node, possibly hours later,
and it runs whether you are logged in or not.

Everything lives on one storage, mounted on every frontend and node:

```
/storage/budejovice1/home/xszum00/
  anonymizer/   the git checkout and its .venv (code only)
  root/         resource root: data/ and models/ (base models, trained models,
                models/trained.json)
  results/      results/<name>.json and .md of every job
  logs/         each job's output, <job id>.pbs-m1.metacentrum.cz.OU
  cache/        the prediction cache of `experiments run`, per device
  tools/        uv, its cache and its Python
```

A job (`train.pbs`) copies `root/data`, the config's base model and its
tokenizer (`base_models.py` reads them from the catalog: GLiNER and mDeBERTa's
tokenizer, or XLM-RoBERTa large and its tokenizer) into its scratch,
trains there with the scratch as the resource root, then moves the trained
model into `root/models/` and lists it in `root/models/trained.json`
(`keep_trained.py`, under a lock, since jobs finish side by side) and copies
the results into `results/`. PBS deletes the scratch when the job ends.

## Privacy

Homes are created readable by every MetaCentrum user (`drwxr-xr-x`, group
`meta`) with umask `0022`. `setup.sh` closes the storage home (`chmod 700`)
and `env.sh` sets `umask 077` for everything the scripts and jobs write. Other
users still see the job list (`qstat`: user, job name, resources) and command
lines on a frontend (`ps`), so neither may hold a password or personal data.
CESNET's administrators can read everything. Weights trained on CNEC or UNER
hold real public names: they stay in `root/models/` and never leave it.

## Once

1. On the frontend, clone and set up (installs uv, syncs the `train` group;
   rerun after every `git pull`):

   ```sh
   git clone https://github.com/martinszuc/anonymizer.git /storage/budejovice1/home/xszum00/anonymizer
   /storage/budejovice1/home/xszum00/anonymizer/scripts/metacentrum/setup.sh
   ```

2. On the Mac, copy the corpora and the base models with their tokenizers
   (GLiNER and XLM-RoBERTa large, about 8 GB), readable by you only, and
   verify them there against the catalog; the password is asked once. Fetch
   XLM-R first if it is not stored (`uv run python scripts/download.py fetch
   xlm-roberta-large`); rsync copies only what the storage lacks:

   ```sh
   scripts/metacentrum/push-data.sh
   ```

   The small corpora can instead be fetched on the frontend from their
   official sources, checked against the catalog like any download (WikiGoldSK
   1 MB, SlavicNER 15 MB; CNEC and UNER-SK the same way):

   ```sh
   source /storage/budejovice1/home/xszum00/anonymizer/scripts/metacentrum/env.sh
   cd $REPO
   uv run --no-sync python scripts/download.py --root $ROOT fetch wikigoldsk --yes
   uv run --no-sync python scripts/download.py --root $ROOT fetch slavicner --yes
   ```

## Every run

On the frontend:

```sh
source /storage/budejovice1/home/xszum00/anonymizer/scripts/metacentrum/env.sh
cd $REPO
CLUSTER=any scripts/metacentrum/submit.sh experiments/configs/train-smoke.toml
qstat -x -u $USER                    # Q queued, R running, F finished
qstat -xf <job id> | grep Exit_status  # 0: it worked
tail -30 $LOGS/<job id>*.OU           # the GPU it ran on, the loss, the scores
```

The smoke run trains 40 steps; when it passes, submit the real runs pinned to
one cluster:

```sh
CLUSTER=fobos scripts/metacentrum/submit.sh experiments/configs/train-cs-sk-ce.toml base 1 2
```

The token classifier (`experiments/README.md`, *The token classifier*) has its
own smoke run and is submitted the same way; its configs were never run
elsewhere, so they keep their names with `TAG=`:

```sh
TAG= CLUSTER=any scripts/metacentrum/submit.sh experiments/configs/train-xlmr-smoke.toml
TAG= CLUSTER=fobos scripts/metacentrum/submit.sh experiments/configs/train-cs-sk-xlmr-ce.toml
```

Both train in bf16, which needs CUDA. XLM-R large has 560 million parameters
against GLiNER's 290 million, so a step costs more; the smoke run's
`seconds_per_step` tells whether the 2-hour limit holds 4,200 steps.

The configs with WikiGoldSK and SlavicNER added (`-more`) were never run
elsewhere either; they read every dev and test split to drop repeated text
(`drop_overlap`), so the corpora must all be in `$ROOT/data`:

```sh
TAG= CLUSTER=fobos scripts/metacentrum/submit.sh experiments/configs/train-cs-sk-xlmr-ce-more.toml
TAG= CLUSTER=fobos scripts/metacentrum/submit.sh experiments/configs/train-cs-sk-ce-more.toml
```

`base` is the config's own seed, `1 2` its replicates (`<model>-gpu-s1`,
`<model>-gpu-s2` with the default tag); each seed is its own job, and they run
side by side. `qdel <job id>` cancels one. A config path is given relative to
the checkout; the scripts refuse any other before queueing. Each job asks for 1 GPU with at least 16 GB, 2 CPUs,
24 GB of memory, 40 GB of scratch and 2 hours (`submit.sh`, `train.pbs`); a
2,000-step run took about 8 minutes of training on an L40S.

Ask for little: training runs on the GPU, so 2 CPUs feed it. On 2026-10-22 two
jobs asking for 4 CPUs waited over 10 hours while fobos had free GPUs on nodes
with only 2–3 free CPUs (the rest held by CPU jobs). A job that waits long can be
made smaller while queued: `pbsnodes fobos<N>.meta.zcu.cz` shows a node's free
CPUs, GPUs and memory, and `qalter -l select=... <job id>` changes the request.

A pinned cluster must serve the `gpu` queue: `pbsnodes <node> | grep
queue_list` shows the queues of one of its nodes. galdor is not in `gpu`
(its nodes ran `gpu_long` jobs), and jobs pinned to it wait forever with `Not Running: Insufficient
amount of resource: queue_list` (`qstat -f <job id> | grep comment`). fobos
(NVIDIA L40S) serves `gpu`.

`--tag gpu` (`TAG`, the default) names the runs `<name>-gpu` and
`<model>-gpu`, so a config already run on the Mac keeps its results and model.
A config never run elsewhere is submitted with `TAG=` and keeps its name.

Run configs naming the trained models are scored on a GPU node: `run.pbs`
runs `experiments run --device cuda`, so GLiNER predicts on the card
(NameTag 3 and the rest on the CPU). Each config is its own job, started only
after the one before it ended, since they share the prediction cache:

```sh
scripts/metacentrum/evaluate.sh experiments/configs/rq6-gpu-dev.toml experiments/configs/rq7-dev.toml
```

Each job asks for 1 GPU with at least 16 GB, 4 CPUs, 32 GB of memory and 4
hours (`evaluate.sh`, `run.pbs`; `rq6-gpu-dev` and `rq7-dev`, chained, finished
30 minutes apart on an L40S), on fobos unless `CLUSTER=` names another
cluster (`CLUSTER=any` lets PBS pick, for a smoke test). Scores compared in
one table come from one kind of card, as the models in it were trained on one.
The predictions go to `cache/` in files of the device's own
(`<split>@cuda.json`), never mixed with what a CPU predicted
(`experiments/README.md`, *Cache*); the results record the card under
`machine`.

`COMMAND=errors scripts/metacentrum/evaluate.sh <config>` runs `experiments errors`
instead, from the same cache (what kind of names each system misses).

Never score a model while it is being retrained: the run would cache the new
weights' predictions under the old version. Submitted together with training,
`AFTER=<job id>:<job id> scripts/metacentrum/evaluate.sh ...` starts only once
those training jobs succeeded.

On the Mac, copy the results of both kinds into `experiments/results/`; a
file already there is never replaced:

```sh
scripts/metacentrum/pull-results.sh
```

### The language model checker

A config with a `checker` (`experiments/README.md`, *A language model as
checker*) needs llama.cpp built for CUDA and the model in `root/models/`. A
branch gets a checkout of its own, so the main one stays as it is; the scripts
work on the checkout they belong to:

```sh
source /storage/budejovice1/home/xszum00/anonymizer/scripts/metacentrum/env.sh
cd $REPO && git fetch && git worktree add $STORE/wt/llm-checker origin/feat/llm-checker
cd $STORE/wt/llm-checker && unset REPO   # the scripts now find this checkout
LLM=1 scripts/metacentrum/setup.sh
uv run --no-sync python scripts/download.py --root $ROOT fetch gemma-4-31b-it-q4 --yes
CLUSTER=any GPU_MEM=40gb WALLTIME=1:00:00 CACHE=$STORE/cache-smoke \
    scripts/metacentrum/evaluate.sh experiments/configs/llm-checker-smoke.toml
```

The trial takes any free card and keeps its answers in a cache of its own. The
real run is pinned to one cluster and uses the shared cache:
`GPU_MEM=40gb scripts/metacentrum/evaluate.sh experiments/configs/llm-checker-dev.toml`.

A model published without a GGUF file is converted first, on a GPU node, by
`convert.pbs`, which then runs its config. Its weights are stored by hand with a
`source.json` naming repository and commit (`scripts/convert_checker.py`). The
converted model is listed in `trained.json`; give it a resource root of its own,
whose `data/` and `models/*` link to the main one, because a checkout from before
the checker refuses a list that names one.

## The final test

Run once, when the author decided the model was chosen (JOURNAL.md; done on
2026-10-29): the main sets, then the home-advantage sets with a longer limit,
chained like any two run configs:

```sh
WALLTIME=12:00:00 scripts/metacentrum/evaluate.sh experiments/configs/rq6-test.toml experiments/configs/rq6-test-home.toml
```

A final run refuses to start when its results file already exists, so a
duplicate job cannot read the test again. After pulling the results:
`uv run python -m experiments verdict experiments/results/rq6-test.json
--candidate "rules+xlmr|focal-more"`.

## Rules

- **One kind of machine per table.** Models compared in one table are trained
  on one cluster (`CLUSTER=`), and runs from the M4 Pro are not mixed in.
- **The checkout is the code that ran.** Results record its commit; pull and
  rerun `setup.sh` before submitting, not while jobs are queued.
- **Offline.** Jobs run with `HF_HUB_OFFLINE=1`; models load from `root/`
  only. The only downloads are uv and the Python packages in `setup.sh`.
