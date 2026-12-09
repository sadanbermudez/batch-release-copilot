
### TAP-CDR_Length (Spearman, n=241; clusters=130, largest=44, Jaccard threshold=0.5; mean nearest-train similarity: random 0.50 vs similarity 0.42)

| features | model | random split | similarity split | gap (sim - random) |
|---|---|---|---|---|
| descriptors | ridge | 0.995 [0.992, 0.996] | 0.995 [0.992, 0.996] | -0.000 |
| descriptors | hgb | 0.977 [0.967, 0.983] | 0.974 [0.962, 0.982] | -0.003 |
| kmer2 | ridge | 0.483 [0.395, 0.568] | 0.419 [0.328, 0.515] | -0.064 |
| kmer2 | hgb | 0.298 [0.199, 0.393] | 0.274 [0.187, 0.375] | -0.024 |
| esm35M | ridge | 0.955 [0.940, 0.965] | 0.945 [0.925, 0.957] | -0.011 |
| esm35M | hgb | 0.721 [0.663, 0.771] | 0.721 [0.662, 0.773] | -0.001 |
| esm150M | ridge | 0.968 [0.957, 0.975] | 0.967 [0.955, 0.975] | -0.001 |
| esm150M | hgb | 0.769 [0.727, 0.816] | 0.751 [0.694, 0.798] | -0.018 |

Paired difference ESM minus descriptors (Spearman, 95% bootstrap CI):

| split | ESM | model | delta |
|---|---|---|---|
| random | esm35M | ridge | -0.039 [-0.053, -0.029] * |
| random | esm35M | hgb | -0.255 [-0.312, -0.205] * |
| random | esm150M | ridge | -0.027 [-0.037, -0.020] * |
| random | esm150M | hgb | -0.208 [-0.247, -0.161] * |
| similarity | esm35M | ridge | -0.050 [-0.068, -0.037] * |
| similarity | esm35M | hgb | -0.253 [-0.309, -0.203] * |
| similarity | esm150M | ridge | -0.028 [-0.039, -0.020] * |
| similarity | esm150M | hgb | -0.223 [-0.274, -0.179] * |

### TAP-PSH (Spearman, n=241; clusters=130, largest=44, Jaccard threshold=0.5; mean nearest-train similarity: random 0.50 vs similarity 0.42)

| features | model | random split | similarity split | gap (sim - random) |
|---|---|---|---|---|
| descriptors | ridge | 0.559 [0.460, 0.648] | 0.570 [0.470, 0.658] | +0.011 |
| descriptors | hgb | 0.471 [0.371, 0.559] | 0.493 [0.390, 0.582] | +0.022 |
| kmer2 | ridge | 0.349 [0.221, 0.453] | 0.374 [0.256, 0.470] | +0.025 |
| kmer2 | hgb | 0.286 [0.179, 0.376] | 0.302 [0.184, 0.396] | +0.016 |
| esm35M | ridge | 0.513 [0.398, 0.599] | 0.522 [0.402, 0.608] | +0.009 |
| esm35M | hgb | 0.367 [0.267, 0.455] | 0.393 [0.289, 0.476] | +0.026 |
| esm150M | ridge | 0.524 [0.419, 0.608] | 0.544 [0.440, 0.625] | +0.020 |
| esm150M | hgb | 0.406 [0.299, 0.491] | 0.386 [0.281, 0.478] | -0.020 |

Paired difference ESM minus descriptors (Spearman, 95% bootstrap CI):

| split | ESM | model | delta |
|---|---|---|---|
| random | esm35M | ridge | -0.046 [-0.132, +0.022] |
| random | esm35M | hgb | -0.103 [-0.188, -0.015] * |
| random | esm150M | ridge | -0.035 [-0.111, +0.037] |
| random | esm150M | hgb | -0.065 [-0.160, +0.022] |
| similarity | esm35M | ridge | -0.048 [-0.118, +0.016] |
| similarity | esm35M | hgb | -0.100 [-0.176, -0.017] * |
| similarity | esm150M | ridge | -0.026 [-0.105, +0.044] |
| similarity | esm150M | hgb | -0.107 [-0.206, -0.020] * |

### TAP-PPC (Spearman, n=241; clusters=130, largest=44, Jaccard threshold=0.5; mean nearest-train similarity: random 0.50 vs similarity 0.42)

| features | model | random split | similarity split | gap (sim - random) |
|---|---|---|---|---|
| descriptors | ridge | 0.348 [0.231, 0.449] | 0.366 [0.247, 0.462] | +0.018 |
| descriptors | hgb | 0.233 [0.109, 0.350] | 0.244 [0.122, 0.356] | +0.012 |
| kmer2 | ridge | 0.282 [0.180, 0.382] | 0.204 [0.094, 0.311] | -0.078 |
| kmer2 | hgb | 0.099 [0.001, 0.212] | 0.120 [0.040, 0.205] | +0.020 |
| esm35M | ridge | 0.374 [0.277, 0.466] | 0.358 [0.266, 0.456] | -0.015 |
| esm35M | hgb | 0.283 [0.194, 0.366] | 0.270 [0.182, 0.351] | -0.014 |
| esm150M | ridge | 0.378 [0.272, 0.471] | 0.353 [0.255, 0.445] | -0.025 |
| esm150M | hgb | 0.292 [0.191, 0.381] | 0.269 [0.171, 0.352] | -0.023 |

Paired difference ESM minus descriptors (Spearman, 95% bootstrap CI):

| split | ESM | model | delta |
|---|---|---|---|
| random | esm35M | ridge | +0.025 [-0.081, +0.135] |
| random | esm35M | hgb | +0.051 [-0.060, +0.162] |
| random | esm150M | ridge | +0.029 [-0.065, +0.133] |
| random | esm150M | hgb | +0.059 [-0.064, +0.178] |
| similarity | esm35M | ridge | -0.008 [-0.120, +0.107] |
| similarity | esm35M | hgb | +0.025 [-0.089, +0.141] |
| similarity | esm150M | ridge | -0.014 [-0.115, +0.084] |
| similarity | esm150M | hgb | +0.025 [-0.102, +0.144] |

### TAP-PNC (Spearman, n=241; clusters=130, largest=44, Jaccard threshold=0.5; mean nearest-train similarity: random 0.50 vs similarity 0.42)

| features | model | random split | similarity split | gap (sim - random) |
|---|---|---|---|---|
| descriptors | ridge | 0.508 [0.413, 0.593] | 0.497 [0.397, 0.583] | -0.011 |
| descriptors | hgb | 0.387 [0.278, 0.489] | 0.359 [0.244, 0.463] | -0.028 |
| kmer2 | ridge | 0.397 [0.292, 0.486] | 0.362 [0.255, 0.465] | -0.035 |
| kmer2 | hgb | 0.229 [0.131, 0.312] | 0.152 [0.056, 0.241] | -0.077 |
| esm35M | ridge | 0.542 [0.445, 0.617] | 0.495 [0.387, 0.574] | -0.048 |
| esm35M | hgb | 0.353 [0.252, 0.431] | 0.349 [0.249, 0.435] | -0.003 |
| esm150M | ridge | 0.566 [0.478, 0.636] | 0.554 [0.459, 0.623] | -0.012 |
| esm150M | hgb | 0.420 [0.328, 0.505] | 0.349 [0.252, 0.425] | -0.071 |

Paired difference ESM minus descriptors (Spearman, 95% bootstrap CI):

| split | ESM | model | delta |
|---|---|---|---|
| random | esm35M | ridge | +0.034 [-0.064, +0.135] |
| random | esm35M | hgb | -0.035 [-0.152, +0.072] |
| random | esm150M | ridge | +0.058 [-0.038, +0.144] |
| random | esm150M | hgb | +0.033 [-0.072, +0.138] |
| similarity | esm35M | ridge | -0.003 [-0.105, +0.100] |
| similarity | esm35M | hgb | -0.010 [-0.116, +0.099] |
| similarity | esm150M | ridge | +0.057 [-0.041, +0.149] |
| similarity | esm150M | hgb | -0.010 [-0.113, +0.088] |

### TAP-SFvCSP (Spearman, n=241; clusters=130, largest=44, Jaccard threshold=0.5; mean nearest-train similarity: random 0.50 vs similarity 0.42)

| features | model | random split | similarity split | gap (sim - random) |
|---|---|---|---|---|
| descriptors | ridge | 0.763 [0.692, 0.815] | 0.756 [0.685, 0.808] | -0.007 |
| descriptors | hgb | 0.785 [0.722, 0.829] | 0.772 [0.701, 0.822] | -0.013 |
| kmer2 | ridge | 0.316 [0.200, 0.424] | 0.238 [0.131, 0.350] | -0.078 |
| kmer2 | hgb | 0.143 [0.051, 0.240] | 0.112 [0.010, 0.213] | -0.031 |
| esm35M | ridge | 0.691 [0.621, 0.749] | 0.660 [0.581, 0.721] | -0.031 |
| esm35M | hgb | 0.547 [0.466, 0.616] | 0.540 [0.463, 0.607] | -0.008 |
| esm150M | ridge | 0.734 [0.670, 0.785] | 0.693 [0.618, 0.751] | -0.042 |
| esm150M | hgb | 0.621 [0.549, 0.676] | 0.619 [0.548, 0.683] | -0.003 |

Paired difference ESM minus descriptors (Spearman, 95% bootstrap CI):

| split | ESM | model | delta |
|---|---|---|---|
| random | esm35M | ridge | -0.072 [-0.127, -0.015] * |
| random | esm35M | hgb | -0.238 [-0.317, -0.169] * |
| random | esm150M | ridge | -0.029 [-0.070, +0.022] |
| random | esm150M | hgb | -0.164 [-0.220, -0.110] * |
| similarity | esm35M | ridge | -0.096 [-0.162, -0.029] * |
| similarity | esm35M | hgb | -0.232 [-0.322, -0.150] * |
| similarity | esm150M | ridge | -0.063 [-0.114, -0.005] * |
| similarity | esm150M | hgb | -0.153 [-0.228, -0.080] * |

### SAbDab-Chen (AUROC, n=2409; clusters=775, largest=360, Jaccard threshold=0.5; mean nearest-train similarity: random 0.79 vs similarity 0.41)

| features | model | random split | similarity split | gap (sim - random) |
|---|---|---|---|---|
| descriptors | ridge | 0.695 [0.675, 0.717] | 0.691 [0.667, 0.715] | -0.005 |
| descriptors | hgb | 0.820 [0.802, 0.839] | 0.720 [0.698, 0.746] | -0.100 |
| kmer2 | ridge | 0.866 [0.851, 0.884] | 0.758 [0.739, 0.779] | -0.108 |
| kmer2 | hgb | 0.832 [0.814, 0.851] | 0.699 [0.677, 0.721] | -0.132 |
| esm35M | ridge | 0.883 [0.869, 0.898] | 0.824 [0.806, 0.843] | -0.059 |
| esm35M | hgb | 0.866 [0.850, 0.882] | 0.756 [0.736, 0.777] | -0.110 |
| esm150M | ridge | 0.891 [0.876, 0.906] | 0.825 [0.808, 0.845] | -0.066 |
| esm150M | hgb | 0.865 [0.850, 0.881] | 0.737 [0.716, 0.759] | -0.129 |

Paired difference ESM minus descriptors (AUROC, 95% bootstrap CI):

| split | ESM | model | delta |
|---|---|---|---|
| random | esm35M | ridge | +0.187 [+0.168, +0.208] * |
| random | esm35M | hgb | +0.046 [+0.028, +0.063] * |
| random | esm150M | ridge | +0.196 [+0.173, +0.215] * |
| random | esm150M | hgb | +0.045 [+0.028, +0.062] * |
| similarity | esm35M | ridge | +0.133 [+0.110, +0.155] * |
| similarity | esm35M | hgb | +0.036 [+0.012, +0.060] * |
| similarity | esm150M | ridge | +0.135 [+0.108, +0.157] * |
| similarity | esm150M | hgb | +0.017 [-0.005, +0.038] |
