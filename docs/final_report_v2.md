# Final benchmark (frozen-v2)

| dataset | role | level | pos | ours (dbl_fisher_wo_fans) | 95% CI | best baseline | baseline AUPRC | diff CI | vs flat | vs hash |
|---|---|---|---|---|---|---|---|---|---|---|
| HI-Small | main (dev) | tx | 1493 | 0.1187 | [0.0948, 0.1430] | midas_r | 0.0045 | [+0.0920, +0.1366] | [+0.0038, +0.0130] | [+0.0057, +0.0144] |
| LI-Small | main (dev) | tx | 1069 | 0.0447 | [0.0297, 0.0619] | midas_r | 0.0023 | [+0.0271, +0.0588] | [-0.0013, +0.0044] | [-0.0010, +0.0049] |
| HI-Medium | main | tx | 11364 | 0.0990 | [0.0831, 0.1160] | midas_r | 0.0026 | [+0.0811, +0.1126] | [+0.0078, +0.0124] | [+0.0082, +0.0129] |
| LI-Medium | main | tx | 5227 | 0.0317 | [0.0232, 0.0410] | midas_r | 0.0017 | [+0.0216, +0.0387] | [+0.0014, +0.0039] | [+0.0018, +0.0043] |
| SAML-D | main (dev) | tx | 3082 | 0.0259 | [0.0235, 0.0290] | iforest | 0.0030 | [+0.0200, +0.0261] | [+0.0138, +0.0172] | [+0.0132, +0.0162] |
| TransXion | main (dev) | tx | 1289 | 0.0086 | [0.0060, 0.0134] | midas_r | 0.0098 | [-0.0064, +0.0038] | [-0.0044, -0.0000] | [-0.0031, -0.0000] |
| Tide-HI | main (dev) | tx | 4838 | 0.0508 | [0.0368, 0.0698] | flowscope_b50 | 0.0170 | [+0.0191, +0.0502] | [-0.0001, +0.0003] | [-0.0002, +0.0003] |
| Tide-LI | main (dev) | tx | 2769 | 0.0241 | [0.0166, 0.0368] | flowscope_b50 | 0.0109 | [+0.0033, +0.0256] | [-0.0002, +0.0001] | [-0.0002, +0.0002] |
| ETH-Phishing | main | account | 1032 | 0.0071 | [0.0062, 0.0084] | iforest | 0.0070 | [-0.0009, +0.0012] | [-0.0028, +0.0001] | [-0.0003, +0.0001] |
| PaySim | control | tx | 2324 | 0.0106 | [0.0101, 0.0113] | iforest | 0.0509 | [-0.0441, -0.0369] | [+0.0005, +0.0017] | [-0.0017, -0.0008] |
| Elliptic | control | account | 1083 | 0.0122 | [0.0114, 0.0135] | midas_r | 0.0179 | [-0.0069, -0.0043] | [-0.0061, -0.0036] | [-0.0005, +0.0008] |

## Criteria

```
{
  "K1": {
    "pass": false,
    "detail": {
      "HI-Medium": true,
      "LI-Medium": true,
      "ETH-Phishing": false
    }
  },
  "K2": {
    "pass": false,
    "detail": {
      "HI-Medium": true,
      "LI-Medium": true,
      "ETH-Phishing": false
    }
  },
  "K3": {
    "pass": true,
    "detail": {
      "HI-Medium": true,
      "LI-Medium": true,
      "ETH-Phishing": true
    }
  },
  "K4": {
    "pass": true,
    "max_seed_variation": 0.05650436603560205,
    "note": "parameter sensitivity: see results/dev_robustness.csv"
  },
  "K5": {
    "pass": false,
    "detail": {
      "HI-Small": 353194.3130398451,
      "LI-Small": 428031.02529859607,
      "HI-Medium": 435701.4138675199,
      "LI-Medium": 449002.0612391976,
      "SAML-D": 458614.28393175994,
      "TransXion": 597839.5885979639,
      "Tide-HI": 382923.4399530017,
      "Tide-LI": 357193.8611928562,
      "ETH-Phishing": 376047.92117316887,
      "PaySim": 110945.26456796515,
      "Elliptic": 95033.75640783011
    }
  },
  "K6": {
    "pass": true,
    "detail": {
      "cons": {
        "helps_on": 2,
        "of": 3
      },
      "chain": {
        "helps_on": 3,
        "of": 3
      },
      "fan_out": {
        "helps_on": 3,
        "of": 3
      },
      "fan_in": {
        "helps_on": 3,
        "of": 3
      },
      "s_choice": {
        "helps_on": 2,
        "of": 3
      }
    }
  },
  "K7": {
    "note": "process rule, applied during development"
  }
}
```