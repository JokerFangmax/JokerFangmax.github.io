---
title: "DINO-GS-SLAM: A Unified Semantic SLAM with DINO-Embedded 3D Gaussian Splatting"
authors:
- Tian Lv
- Ruoyu Fan
- Ho-Jui Fang
- Yihan Li
- Xiaotong Zhou
- Yu-Hui Wen
- Yong-Jin Liu
highlight_authors:
- Ho-Jui Fang

publication_types: ["1"]
publication: "*Image and Graphics (ICIG 2026)*, Lecture Notes in Computer Science, vol. 17180, pp. 142–156, Springer"
publication_short: "ICIG"

abstract: "We present DINO-GS-SLAM, a unified indoor SLAM system that integrates vision-foundation-model semantics into a 3D Gaussian Splatting (3DGS) representation. By embedding DINO features directly into a Gaussian scene model, our approach yields a unified representation that jointly supports camera tracking, high-quality novel view synthesis, and dense semantic feature rendering. To address the high dimensionality of DINO features under SLAM constraints, we propose a codebook-based encoding–decoding strategy that reconstructs a compact semantic feature field while preserving end-to-end differentiability. This representation enables multiple downstream tasks, including open-set semantic segmentation, segmentation tracking, and image captioning, without task-specific retraining. In addition, we incorporate a keyframe-guided diffusion-based refinement module to enhance the perceptual quality of rendered images. Extensive experiments on the TUM RGB-D and Replica datasets demonstrate that our system achieves reliable tracking accuracy across both RGB-D and monocular settings, competitive perceptual rendering quality, and strong open-set semantic segmentation performance, establishing DINO-GS-SLAM as a versatile platform for semantic scene understanding."

# Conference date; the chapter was first published online on 14 November 2026.
date: 2026-10-01
publishDate: 2026-10-01

summary: "A unified indoor SLAM system combining DINO semantic features, compact codebook encoding, and diffusion refinement in a 3D Gaussian scene representation."
tags:
- Semantic SLAM
- 3D Gaussian Splatting
- Vision Foundation Models
- Scene Understanding

featured: true

image:
  alt_text: "DINO-GS-SLAM pipeline overview showing camera tracking, the Gaussian splatting map, and codebook-based DINO feature decoding."

url_pdf: ""
url_code: ""
url_dataset: ""
url_project: ""
url_slides: ""
url_video: ""

url_source: ""

doi: "10.1007/978-981-92-7198-6_11"
links:
- name: Publisher
  url: "https://link.springer.com/chapter/10.1007/978-981-92-7198-6_11"
- name: Google Scholar
  url: "https://scholar.google.com/citations?view_op=view_citation&hl=en&user=GNDtwWQAAAAJ&sortby=pubdate&citation_for_view=GNDtwWQAAAAJ:v_xunPV0uK0C"
---

## Overview

An indoor scene representation needs to support several questions: where is the camera, what does the scene look like from another viewpoint, and what is in the scene? **DINO-GS-SLAM brings these capabilities into one 3D Gaussian representation.** It combines camera tracking and novel view synthesis with dense semantic features that can be reused for scene understanding.

The central challenge is incorporating high-dimensional DINO features into a SLAM system. Our approach uses a compact codebook-based feature representation, keeps semantic rendering differentiable, and adds keyframe-guided diffusion refinement to improve the visual quality of rendered views.

## Method

### A shared representation for tracking, appearance, and semantics

The scene is represented with 3D Gaussian Splatting (3DGS), with DINO features embedded in the Gaussian scene model. This gives the system a common representation for estimating camera motion, synthesizing images, and rendering dense semantic features. The semantic output is a feature field that supports multiple downstream uses, rather than only a single set of task-specific labels.

### Compact semantic features with a codebook

DINO provides rich visual features, but their dimensionality creates a practical challenge for semantic SLAM. We introduce a **codebook-based encoding–decoding strategy** to reconstruct a compact semantic feature field while retaining end-to-end differentiability.

This design addresses two requirements together: a compact representation suitable for SLAM and a differentiable path through semantic feature reconstruction. The reconstructed features remain available to downstream tasks without task-specific retraining of the shared representation.

### Keyframe-guided diffusion refinement

We complement Gaussian rendering with a diffusion-based refinement module guided by keyframes. Its role is to improve the perceptual quality of synthesized images. This addresses the appearance side of the system alongside the semantic representation, so the same framework supports both visual reconstruction and scene understanding.

## Supported tasks

The shared scene representation supports the following outputs and applications:

| Task | Output or capability |
| --- | --- |
| Camera tracking | Camera pose estimation in indoor scenes, evaluated in RGB-D and monocular settings. |
| Novel view synthesis | Images rendered from the Gaussian scene model, with diffusion-based refinement for perceptual quality. |
| Dense semantic feature rendering | DINO-based feature maps rendered from the scene representation. |
| Open-set semantic segmentation | Semantic segmentation using the reusable feature representation. |
| Segmentation tracking | Reuse of semantic features for tracking segmented regions across views. |
| Image captioning | A downstream scene-description task supported by the unified representation. |

The downstream semantic tasks reuse the representation **without task-specific retraining**. This makes the semantic map useful beyond an individual segmentation task.

## Evaluation

We evaluate DINO-GS-SLAM on **TUM RGB-D** and **Replica**, examining camera tracking, perceptual rendering quality, and open-set semantic segmentation. The experiments cover both RGB-D and monocular tracking settings.

The reported findings are reliable tracking, competitive perceptual rendering quality, and strong open-set segmentation performance. Together, these results assess whether a single representation can support localization, visualization, and semantic understanding. The [published chapter](https://link.springer.com/chapter/10.1007/978-981-92-7198-6_11) contains the detailed experimental comparisons; this overview summarizes the qualitative findings reported in its public abstract.

## Publication and citation

The paper appears in *Image and Graphics*, the proceedings of the **14th International Conference on Image and Graphics (ICIG 2026)**, held in Singapore on 1–5 October 2026. It is included in Part III, *Lecture Notes in Computer Science*, volume **17180**, pages **142–156**. See the [proceedings](https://link.springer.com/book/10.1007/978-981-92-7198-6) and [publisher record](https://link.springer.com/chapter/10.1007/978-981-92-7198-6_11).

The chapter was first published online on **14 November 2026**. Springer's bibliographic record uses **2027** as the proceedings year and lists Ho-Jui Fang as **Herui Fang**. The downloadable citation follows that record.

[Download BibTeX](cite.bib)
