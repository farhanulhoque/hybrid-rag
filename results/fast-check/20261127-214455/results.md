# Fast vs thorough citation check: 30 audited verdicts (24 answers)

- Fast = `llama3.1:8b-8k` (the generator, already loaded); thorough = `qwen2.5:14b-8k`
- Verification time per answer, model already loaded: fast median 1.3 s, thorough median 2.4 s

| agreement with the auditor | rate [Wilson 95% CI] |
|---|---|
| thorough (original run) | 26/30 = 87% [70%, 95%] |
| thorough (re-run now) | 26/30 = 87% [70%, 95%] |
| fast | 23/30 = 77% [59%, 88%] |

Fast and thorough (re-run) agree with each other on 24/30.

| # | auditor | thorough | fast | sentence |
|---|---|---|---|---|
| 1 | supported | supported | supported | This association was identified through a genome-wide association study in east Asians, wh |
| 2 | supported | partial | partial | However, [2] states that although TIMI major hemorrhage was increased among subjects witho |
| 3 | supported | partial | unsupported | The myocardial lineage develops from cardiac progenitors of mesodermal origin [1][2][3][4] |
| 4 | supported | supported | supported | This environment is consistent across a set of six human subjects and in rabbits [2]. |
| 5 | supported | supported | supported | No, the engrafted human glial progenitor cells were gap-junction-coupled to host astroglia |
| 6 | supported | supported | supported | The production of ribosomes is ubiquitous and fundamental to life, but defects in ribosome |
| 7 | supported | supported | supported | Transfer of WT CD4(+) T cells into CX3CR1-deficient mice restored the cardinal features of |
| 8 | supported | supported | supported | CLEC-2 activation triggered cell spreading via downregulation of RhoA activity and myosin  |
| 9 | supported | supported | supported | For example, mutations in RPS19 cause Diamond-Blackfan anemia, a disorder characterized by |
| 10 | supported | supported | supported | Ly49Q-dependent polarization and migration are affected by Ly49Q regulation of membrane ra |
| 11 | supported | supported | supported | Yes, the cortical representation of the speech envelope is enhanced by the presentation of |
| 12 | supported | supported | supported | As long as vitamin D status is ensured, calcium intake levels of more than 800 mg/d may be |
| 13 | partial | partial | unsupported | No, basophils actually promote the development of lupus nephritis in SLE patients by homin |
| 14 | partial | supported | supported | Th17 cells play essential roles in various inflammatory diseases, such as experimental aut |
| 15 | supported | supported | supported | CX3CR1 signaling promoted T(H)2 survival in the inflamed lungs [1]. |
| 16 | supported | supported | supported | CX3CR1 signaling promotes T(H)2 survival in the inflamed lungs [1]. |
| 17 | supported | supported | unsupported | The nitration of TCR-CD8 is induced by MDSCs through hyperproduction of reactive oxygen sp |
| 18 | supported | supported | supported | No, the risk of self-harm in female prisoners is more than ten times that of male prisoner |
| 19 | supported | supported | supported | The expression of miR-184 regulates the expression of Numblike (Numbl), a known regulator  |
| 20 | supported | supported | supported | Thus, activation of CLEC-2 by PDPN rearranges the actin cytoskeleton in DCs to promote eff |
| 21 | partial | partial | partial | Transfer of WT CD4(+) T cells into CX3CR1-deficient mice restored the cardinal features of |
| 22 | partial | partial | partial | This inhibition leads to reduced glutamate secretion, cystine uptake, and incorporation in |
| 23 | supported | partial | supported | Studies in the mouse embryo and the mouse embryonic stem cell differentiation model have p |
| 24 | supported | supported | unsupported | Trachoma is an unnecessary public health problem in Ayod [1]. |
| 25 | supported | supported | supported | Mms21-dependent sumoylation requires binding of ATP to Smc5, a step that is part of the li |
| 26 | partial | partial | supported | Ly49Q regulates membrane raft functions, which are crucial for neutrophil polarization and |
| 27 | supported | supported | supported | In individuals with SLE, elevated serum IgE, self-reactive IgEs, and activated basophils t |
| 28 | supported | supported | supported | Yes, angiotensin converting enzyme inhibitors can be associated with a syndrome of "functi |
| 29 | supported | supported | supported | CLEC-2 activation triggered F-actin-rich protrusions via Vav signaling and Rac1 activation |
| 30 | supported | supported | supported | This form of acute renal failure can develop shortly after initiation of ACE inhibitor the |
