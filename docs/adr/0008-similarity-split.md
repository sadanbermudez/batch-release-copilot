# ADR 0008: Validate developability models on a sequence-similarity split

Status: accepted, 2026-12-09

## Context
Therapeutic antibodies share frameworks and germlines. A random split puts near-copies of a test antibody in the training set, so a model can score well by recalling the neighbour. A discovery team does not ask "can the model predict an antibody it has almost seen". It asks about a new campaign, whose sequences are often far from the training set. The split decides which question the number answers.

## Decision
- **Primary estimate: group k-fold on sequence clusters.** Heavy and light chain are concatenated; each sequence becomes a set of 3-mers; pairwise Jaccard similarity is computed; sequences are linked when similarity is at or above a threshold; connected components (single linkage) are the clusters. Whole clusters go to one fold (greedy balancing, 5 folds). The threshold is the lowest one on a 0.40-0.95 grid for which the largest cluster is at most 20 percent of the data. Lowest means strictest, and the cap keeps the folds balanceable.
- **Always report the random 5-fold split next to it**, with the same models and the same bootstrap, and report the gap. The mean nearest-training-neighbour similarity of the test rows is reported for both splits, to show the similarity split really is harder in sequence space.
- **Tests.** No cluster appears in both train and test in any fold; the random split is shown to leak clusters (so the test can fail).
- Three seeds per split (different fold assignment); 95 percent CIs by bootstrap over antibodies, averaging the metric over the three seeds in each replicate. Differences between feature sets are paired bootstraps on the same resamples.

## Alternatives
- **mmseqs2 or CD-HIT clustering at a stated percent identity.** The standard choice, and the right one for production. It is not installed on this machine, so k-mer Jaccard stands in. Jaccard on 3-mers is an alignment-free proxy; thresholds are not percent identity and are not comparable to published splits.
- **Cluster on CDR-H3 only.** Closer to what makes a new campaign new, but needs CDR numbering (ANARCI) that is not set up here. Worth doing next.
- **Split by time, by target or by source (e.g. clinical stage).** More realistic still, but the public sets do not carry the metadata.

## Consequences
- Single linkage can chain unrelated sequences into one large cluster; the 20 percent cap limits this but does not remove it. Folds are therefore uneven in difficulty.
- A similarity split is still not a prospective test. Both public datasets are small, and the remaining generalisation gap to a new campaign is unmeasured.
- Numbers from this split are not comparable to numbers from papers that use other splits.
