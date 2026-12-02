# 文献知识图谱：local-example-A

> 状态：**success** — 全部节点/边的证据逐字命中，关系两端类型与来源合规，同名冲突均已处置

> 由 check_and_build.py 从 graph.json 自动生成；每条节点/边后的 [S?:段落ID] 可回到 corpus 原文逐字核对。段落 ID 是材料自带标识，不是 PDF 页码。

## 来源

- **S1** `PMC10495977.xml`：A BERT-Span model for Chinese named entity recognition in rehabilitation medicine（DOI 10.7717/peerj-cs.1535；作者 Jinhong Zhong; Zhanxiang Xuan; Kang Wang; Zhou Cheng；许可证 —；65 段）
- **S2** `PMC10773720.xml`：BERT-based tourism named entity recognition: making use of social media for travel recommendations（DOI 10.7717/peerj-cs.1731；作者 Dhomas Hatta Fudholi; Annisa Zahra; Septia Rani; Sheila Nurul Huda; Irving Vitra Paputungan; Zainudin Zukhri; Kaize Shi；许可证 —；54 段）

## 概览

- 节点 38（按类型：conclusion 4、dataset 2、method 10、metric 1、paper 2、researcher 11、result 5、task 3）
- 边 61（按关系：addresses 2、authored_by 11、evaluated_on 4、instance_of 3、measured_by 4、outperforms 5、reported_in 20、supports 3、uses 9）
- 跨篇共享概念 4；合并 4；声明不合并 8
- 证据 151 条，其中逐字命中 127 条

## 节点（按论文分组；名称 → [S?:段落ID]「原文短引」）

### S1 A BERT-Span model for Chinese named entity recognition in rehabilitation medicin

- paper/instance **A BERT-Span model for Chinese named entity recognition in rehabilitation medicine**（又称 10.7717/peerj-cs.1535、PMC10495977.xml） `P_S1`
  - [S1:manifest]「A BERT-Span model for Chinese named entity recognition in rehabilitation medicine」
- researcher/instance **Jinhong Zhong** `R_S1_1`
  - [S1:manifest]「Jinhong Zhong」
- researcher/instance **Zhanxiang Xuan** `R_S1_2`
  - [S1:manifest]「Zhanxiang Xuan」
- researcher/instance **Kang Wang** `R_S1_3`
  - [S1:manifest]「Kang Wang」
- researcher/instance **Zhou Cheng** `R_S1_4`
  - [S1:manifest]「Zhou Cheng」
- task/concept **named entity recognition**（又称 NER） ← 已合并 S2_ner `S1_ner`
  - [S1:p06]「named entity recognition (NER) plays a vital role in automatically extracting predefined entities from extensi…」
  - [S1:p13]「numerous tasks in NER require a large amount of annotated data」
  - 说明：从自由文本中识别并分类预定义实体的通用任务。两篇论文都以它为研究对象，但语言、领域和数据集不同；合并的只是任务概念。；S2 对 NER 的定义：给文本中的词或短语分配标签或语义类别。与 S1 指向同一通用任务，合并为同一概念节点。
- task/instance **rehabilitation named entity recognition**（又称 Chinese rehabilitation medicine named entity recognition） `S1_task`
  - [S1:p42]「the BERT-Span compared to the BERT-softmax, BERT-BiLSTM-CRF models on a self-built rehabilitation corpus for t…」
  - [S1:p53]「we have only validated the performance of the Chinese rehabilitation medicine named entity recognition task on…」
  - 说明：S1 研究的具体任务：在中文康复医学文本上做命名实体识别（六类实体，含长实体与嵌套实体）。它是 S1 特有的任务设定，不等于 S2 的英文旅游 NER。
- method/concept **BERT**（又称 bidirectional encoder representation from transformers、bidirectional encoder representations from transformers） ← 已合并 S2_bert `S1_bert`
  - [S1:p13]「BERT make outstanding achievements in the field of named entity recognition (Devlin et al., 2018)」
  - [S1:p43]「BERT-softmax, bidirectional encoder representation from transformers-softmax」
  - 说明：预训练语言模型（Devlin et al., 2018）。S1 把它当作特征抽取器，与 softmax / BiLSTM-CRF / Span 解码器组合成基线和本文模型。；S2 所用的预训练语言模型，同样引自 Devlin et al. (2018)。与 S1 合并为同一方法概念；两篇各自加载的权重（S2 用 BERT-base-cased）不是同一模型实例。
- method/concept **Span** `S1_span`
  - [S1:p07]「Span can handle long medical entities and nested entities very well」
  - [S1:p24]「The Span model uses double sequence tagging in the decoding process」
  - 说明：用起止位置双序列标注来抽取实体的解码方式；S1 认为它比 CRF 序列标注更适合长实体和嵌套实体。
- method/concept **BiLSTM-CRF** ← 已合并 S2_crf `S1_crf`
  - [S1:p44]「On this basis, BiLSTM-CRF is advantageous for entity recognition compared to softmax」
  - [S1:p37]「BERT-softmax and BERT-BiLSTM-CRF are the most widely used baseline models in the field of named entity recogni…」
  - 说明：双向 LSTM 加条件随机场的序列标注架构。S1 用它作基线，S2 把它作为作者先前工作的模型；两篇指的是同一类架构，不是同一个训练好的模型。；S2 中作为对比对象的架构：作者先前工作（Zahra, Hidayatullah & Rani, 2022）用它开发 NER 模型。与 S1 的 BiLSTM-CRF 是同类架构，合并为概念。
- metric/concept **F1**（又称 F1 value、F1-score） ← 已合并 S2_f1 `S1_f1`
  - [S1:p03]「our model achieved the highest F1 value for the named entity recognition task in the rehabilitation medicine c…」
  - [S1:p44]「BERT-BiLSTM-CRF outperforms BERT-softmax in terms of recall (R) and F1-score metrics」
  - 说明：精确率与召回率的调和平均，两篇都用它作为 NER 的评价指标。指标定义相同，但两篇的 F1 数值是在不同数据集上得到的，不能互相比较。；S2 的评价指标，定义为精确率与召回率的调和平均。与 S1 的 F1 合并为同一指标概念。
- method/instance **BERT-Span**（又称 BERT-Span model） `S1_bertspan`
  - [S1:p02]「we construct the BERT-Span model to complete the Chinese rehabilitation medicine named entity recognition task」
  - [S1:p24]「The Span model uses double sequence tagging in the decoding process」
  - 说明：S1 提出的模型：BERT 编码 + Span 双序列标注解码，用于中文康复医学 NER。它是 S1 特有的模型实例，和 S2 的 BERT-based 模型不是同一个模型。
- method/instance **BERT-softmax** `S1_softmax`
  - [S1:p44]「BERT-BiLSTM-CRF outperforms BERT-softmax in terms of recall (R) and F1-score metrics」
  - 说明：S1 的基线模型之一：BERT 编码 + softmax 解码。
- method/instance **BERT-BiLSTM-CRF** `S1_bbc`
  - [S1:p44]「BERT-BiLSTM-CRF outperforms BERT-softmax in terms of recall (R) and F1-score metrics」
  - [S1:p37]「BERT-softmax and BERT-BiLSTM-CRF are the most widely used baseline models in the field of named entity recogni…」
  - 说明：S1 的基线模型之一：BERT 编码 + BiLSTM-CRF 解码，在自建康复语料上训练得到；不同于 S1 p13 中转述的 Zhang et al. (2019) 的同名模型。
- dataset/instance **rehabilitation corpus**（又称 self-built rehabilitation corpus） `S1_corpus`
  - [S1:p42]「on a self-built rehabilitation corpus for the rehabilitation named entity recognition task」
  - [S1:p20]「To sum up, we collects 10,000 corpora in the field of rehabilitation medicine, and marks 2,500 of them manuall…」
  - 说明：S1 自建的中文康复医学语料：收集 10,000 篇，其中 2,500 篇人工标注；数据来自康复指南、学位论文与书籍。不是公开数据集，也不同于 S2 的英文旅游文章数据。
- result/instance **our model achieved the highest F1 value** `S1_res`
  - [S1:p03]「Compared to existing baseline models, our model achieved the highest F1 value for the named entity recognition…」
  - 说明：在自建康复语料、5 折交叉验证下，BERT-Span 的 F1 高于 BERT-softmax 与 BERT-BiLSTM-CRF。绝对数值只在 Figure 3 中，正文段落未给出，故这里不记录数值。
- result/instance **highest increase of 1.8%** `S1_res2`
  - [S1:p46]「In terms of F1 metrics, BERT-softmax increases by 1.7%, BERT-BiLSTM-CRF increases by 1.37%, and BERT-Span has …」
  - 说明：把 7,500 篇模型标注数据加入训练集后，BERT-Span 的 F1 提升 1.8%，高于 BERT-softmax 的 1.7% 和 BERT-BiLSTM-CRF 的 1.37%。
- conclusion/instance **BERT-Span model is more suitable for named entity recognition studies in rehabilitation medicine** `S1_conc`
  - [S1:p52]「The experimental results demonstrate that the BERT-Span model is more suitable for named entity recognition st…」
  - 说明：S1 的核心结论：在康复医学 NER 上，BERT-Span 比两个基线更合适；依据是同语料对比实验和扩充训练集实验。
- conclusion/instance **effectiveness on Chinese NERs from other rehabilitation datasets needs further validation** `S1_limit`
  - [S1:p53]「its effectiveness on Chinese NERs from other rehabilitation datasets needs further validation」
  - 说明：S1 自己声明的局限：只在自建语料上验证，对其他康复数据集和其他语言领域的效果未知。
- conclusion/instance **The amount of data is still an important factor limiting the performance of the model** `S1_conc2`
  - [S1:p46]「The amount of data is still an important factor limiting the performance of the model」
  - 说明：S1 基于扩充训练集实验得出的结论：三个模型的 F1 都随训练数据量增加而提升。

### S2 BERT-based tourism named entity recognition: making use of social media for trav

- paper/instance **BERT-based tourism named entity recognition: making use of social media for travel recommendations**（又称 10.7717/peerj-cs.1731、PMC10773720.xml） `P_S2`
  - [S2:manifest]「BERT-based tourism named entity recognition: making use of social media for travel recommendations」
- researcher/instance **Dhomas Hatta Fudholi** `R_S2_1`
  - [S2:manifest]「Dhomas Hatta Fudholi」
- researcher/instance **Annisa Zahra** `R_S2_2`
  - [S2:manifest]「Annisa Zahra」
- researcher/instance **Septia Rani** `R_S2_3`
  - [S2:manifest]「Septia Rani」
- researcher/instance **Sheila Nurul Huda** `R_S2_4`
  - [S2:manifest]「Sheila Nurul Huda」
- researcher/instance **Irving Vitra Paputungan** `R_S2_5`
  - [S2:manifest]「Irving Vitra Paputungan」
- researcher/instance **Zainudin Zukhri** `R_S2_6`
  - [S2:manifest]「Zainudin Zukhri」
- researcher/instance **Kaize Shi** `R_S2_7`
  - [S2:manifest]「Kaize Shi」
- task/concept **named entity recognition**（又称 NER） ← 已合并 S2_ner `S1_ner`
  - [S2:p08]「Named entity recognition (NER) is a method that is believed to solve these issues」
  - [S2:p08]「NER assigns labels (classes) or semantic categories to words or phrases found in a text」
  - 说明：从自由文本中识别并分类预定义实体的通用任务。两篇论文都以它为研究对象，但语言、领域和数据集不同；合并的只是任务概念。；S2 对 NER 的定义：给文本中的词或短语分配标签或语义类别。与 S1 指向同一通用任务，合并为同一概念节点。
- method/concept **BERT**（又称 bidirectional encoder representation from transformers、bidirectional encoder representations from transformers） ← 已合并 S2_bert `S1_bert`
  - [S2:p18]「we used a model that had been pre-trained utilizing BERT to perform the NER task」
  - [S2:p18]「It was introduced in Devlin et al. (2018) as a technique for pre-training deep bidirectional representations f…」
  - 说明：预训练语言模型（Devlin et al., 2018）。S1 把它当作特征抽取器，与 softmax / BiLSTM-CRF / Span 解码器组合成基线和本文模型。；S2 所用的预训练语言模型，同样引自 Devlin et al. (2018)。与 S1 合并为同一方法概念；两篇各自加载的权重（S2 用 BERT-base-cased）不是同一模型实例。
- method/concept **BiLSTM-CRF** ← 已合并 S2_crf `S1_crf`
  - [S2:p33]「experiments in developing NER model using BiLSTM-CRF (Zahra, Hidayatullah & Rani, 2022)」
  - [S2:p10]「The BiLSTM-CRF model is utilized in the biomedical arena to recognize drug names in biomedical publications」
  - 说明：双向 LSTM 加条件随机场的序列标注架构。S1 用它作基线，S2 把它作为作者先前工作的模型；两篇指的是同一类架构，不是同一个训练好的模型。；S2 中作为对比对象的架构：作者先前工作（Zahra, Hidayatullah & Rani, 2022）用它开发 NER 模型。与 S1 的 BiLSTM-CRF 是同类架构，合并为概念。
- metric/concept **F1**（又称 F1 value、F1-score） ← 已合并 S2_f1 `S1_f1`
  - [S2:p21]「The F1-score is the harmonic mean of precision and recall」
  - [S2:p21]「The F1-score is used to assess its performance」
  - 说明：精确率与召回率的调和平均，两篇都用它作为 NER 的评价指标。指标定义相同，但两篇的 F1 数值是在不同数据集上得到的，不能互相比较。；S2 的评价指标，定义为精确率与召回率的调和平均。与 S1 的 F1 合并为同一指标概念。
- task/instance **tourism named entity recognition** `S2_task`
  - [S2:p02]「Our developed tourism named entity recognition (NER) model specifies three different tourist destinations」
  - [S2:p36]「We created BERT-based tourism named entity recognition model that highlights tourist destinations in one query…」
  - 说明：S2 的具体任务：从英文旅游文章与帖子中识别三类旅游目的地实体（heritage、natural、purposefully built）。S2 p11 提到的同名任务是 Vijayakrishna & Sobha (2008) 的泰米尔语工作，不是同一对象。
- method/instance **BERT-based tourism named entity recognition model**（又称 BERT-based NER、BERT-based NER model、tourism named entity recognition (NER) model） `S2_model`
  - [S2:p36]「We created BERT-based tourism named entity recognition model that highlights tourist destinations in one query…」
  - [S2:p02]「Our developed tourism named entity recognition (NER) model specifies three different tourist destinations」
  - 说明：S2 训练的模型实例：BERT-base-cased（线性 token 分类层），经超参数调优选出。与 S1 的 BERT-Span 是不同模型，不能合并，也没有在同一数据集上的对比。
- method/instance **BERT-base-cased** `S2_cased`
  - [S2:p20]「We also used two distinct BERT models, BERT-base-cased and BERT-base-uncased, to test our hypothesis」
  - [S2:p24]「The BERT-base-cased model has a linear layer on top of the output of the hidden states, and this layer functio…」
  - 说明：S2 最终采用的预训练权重配置。
- method/instance **BERT-base-uncased** `S2_uncased`
  - [S2:p20]「We also used two distinct BERT models, BERT-base-cased and BERT-base-uncased, to test our hypothesis」
  - 说明：S2 做对照的另一种预训练权重配置。
- dataset/instance **various tourism-related community articles and posts** `S2_data`
  - [S2:p02]「The dataset is taken from various tourism-related community articles and posts」
  - [S2:p14]「We collected 183,507 tokens from 92 articles with 8,500 sentences and 17,137 different words」
  - 说明：S2 自建数据：爬取的英文旅游文章（92 篇、183,507 个词元、8,500 句），按 80:20 划分训练/测试集。不是 S1 的康复语料。
- result/instance **average F1-score of 0.80** `S2_res`
  - [S2:p03]「The model achieved an average F1-score of 0.80 and has been implemented into a traveling destination recommend…」
  - [S2:p24]「These hyperparameters resulting the best model with average F1-score of 0.80」
  - 说明：S2 模型在测试集上的平均 F1。该数值只属于 S2 的数据与设置，不与 S1 的结果合成结论。
- result/instance **F1-score is degraded to 0.61 and 0.29** `S2_res_lr`
  - [S2:p24]「We tried 0.0001 and 0.000001 as the other values in terms of learning rates. By doing so, the F1-score is degr…」
  - 说明：S2 的超参数对照结果：学习率改为 0.0001 / 0.000001 时平均 F1 降到 0.61 / 0.29。
- result/instance **BiLSTM-CRF-based model (75.25% in F1-score)** `S2_cited`
  - [S2:p33]「our BERT-based model is proven to deliver better performance (80% in F1-score) rather than the BiLSTM-CRF-base…」
  - 说明：S2 转述其先前工作（Zahra, Hidayatullah & Rani, 2022）的 BiLSTM-CRF 模型结果。该数值不是本论文重新实验得到，标注为 cited。
- method/instance **travel location recommendation system**（又称 recommendation engine） `S2_rec`
  - [S2:p36]「The model has been integrated into a travel location recommendation system with an average F1-score of 0.80」
  - [S2:p13]「develop a recommendation engine in tourism domain that is based on BERT-based NER」
  - 说明：把 S2 的 NER 模型封装成的 Web 应用：按查询中目的地出现的热度给出推荐。
- conclusion/instance **Travelers can get rapid recommendations using this approach based on the popularity of destinations visited in the query context** `S2_conc`
  - [S2:p36]「Travelers can get rapid recommendations using this approach based on the popularity of destinations visited in…」
  - [S2:p30]「The survey was completed by 40 people ranging in age from 17 to 54」
  - 说明：S2 的结论：基于 NER 的推荐能按目的地热度给出快速推荐；用户调查的平均兴趣度高于 4（1–5 分制，40 人）。

## 关系（from →relation→ to；条件；证据）

### addresses

- `S1_e_addr` **BERT-Span** →addresses→ **rehabilitation named entity recognition** `S1_task`
  - [S1:p02]「we construct the BERT-Span model to complete the Chinese rehabilitation medicine named entity recognition task」
- `S2_e_addr` **BERT-based tourism named entity recognition model** →addresses→ **tourism named entity recognition** `S2_task`
  - [S2:p36]「We created BERT-based tourism named entity recognition model that highlights tourist destinations in one query…」

### authored_by

- （全部由脚本按清单元数据自动生成：论文—作者、实例—论文）

### evaluated_on

- `S1_e_eval_span` **BERT-Span** →evaluated_on→ **rehabilitation corpus** `S1_corpus`；条件：self-built rehabilitation corpus, 5-fold cross-validation
  - [S1:p42]「the BERT-Span compared to the BERT-softmax, BERT-BiLSTM-CRF models on a self-built rehabilitation corpus for t…」
  - [S1:p42]「a 5-fold cross-validation is employed」
- `S1_e_eval_soft` **BERT-softmax** →evaluated_on→ **rehabilitation corpus** `S1_corpus`；条件：self-built rehabilitation corpus, 5-fold cross-validation
  - [S1:p42]「the BERT-Span compared to the BERT-softmax, BERT-BiLSTM-CRF models on a self-built rehabilitation corpus」
  - [S1:p42]「a 5-fold cross-validation is employed」
- `S1_e_eval_bbc` **BERT-BiLSTM-CRF** →evaluated_on→ **rehabilitation corpus** `S1_corpus`；条件：self-built rehabilitation corpus, 5-fold cross-validation
  - [S1:p42]「the BERT-Span compared to the BERT-softmax, BERT-BiLSTM-CRF models on a self-built rehabilitation corpus」
  - [S1:p42]「a 5-fold cross-validation is employed」
- `S2_e_eval` **BERT-based tourism named entity recognition model** →evaluated_on→ **various tourism-related community articles and posts** `S2_data`；条件：80:20 train/test split of the crawled English tourism articles
  - [S2:p02]「Our developed tourism named entity recognition (NER) model specifies three different tourist destinations: her…」
  - [S2:p19]「We adopted an 80:20 split」

### instance_of

- `S1_e_task_of` **rehabilitation named entity recognition** →instance_of→ **named entity recognition** `S1_ner`
  - [S1:p42]「on a self-built rehabilitation corpus for the rehabilitation named entity recognition task」
- `S1_e_bbc_crf` **BERT-BiLSTM-CRF** →instance_of→ **BiLSTM-CRF** `S1_crf`
  - [S1:p44]「BERT-BiLSTM-CRF outperforms BERT-softmax in terms of recall (R) and F1-score metrics」
- `S2_e_task_of` **tourism named entity recognition** →instance_of→ **named entity recognition** `S1_ner`
  - [S2:p02]「Our developed tourism named entity recognition (NER) model specifies three different tourist destinations」

### measured_by

- `S1_e_m1` **our model achieved the highest F1 value** →measured_by→ **F1** `S1_f1`
  - [S1:p03]「Compared to existing baseline models, our model achieved the highest F1 value for the named entity recognition…」
- `S1_e_m2` **highest increase of 1.8%** →measured_by→ **F1** `S1_f1`
  - [S1:p46]「In terms of F1 metrics, BERT-softmax increases by 1.7%, BERT-BiLSTM-CRF increases by 1.37%, and BERT-Span has …」
- `S2_e_m1` **average F1-score of 0.80** →measured_by→ **F1** `S1_f1`
  - [S2:p03]「The model achieved an average F1-score of 0.80 and has been implemented into a traveling destination recommend…」
- `S2_e_m2` **F1-score is degraded to 0.61 and 0.29** →measured_by→ **F1** `S1_f1`
  - [S2:p24]「By doing so, the F1-score is degraded to 0.61 and 0.29, respectively」

### outperforms

- `S1_e_out_soft` **BERT-Span** →outperforms→ **BERT-softmax** `S1_softmax`；条件：F1 value, self-built rehabilitation corpus, 5-fold cross-validation
  - [S1:p52]「The experimental results demonstrate that the BERT-Span model is more suitable for named entity recognition st…」
  - [S1:p42]「a 5-fold cross-validation is employed」
- `S1_e_out_bbc` **BERT-Span** →outperforms→ **BERT-BiLSTM-CRF** `S1_bbc`；条件：F1 gain after adding 7,500 model annotated data to the training set; common test set of 1,250 manually labeled data
  - [S1:p46]「In terms of F1 metrics, BERT-softmax increases by 1.7%, BERT-BiLSTM-CRF increases by 1.37%, and BERT-Span has …」
  - [S1:p45]「Among the 2,500 manually labeled data, 1,250 data were randomly selected as a common test set for two sets of …」
- `S1_e_bbc_soft` **BERT-BiLSTM-CRF** →outperforms→ **BERT-softmax** `S1_softmax`；条件：recall (R) and F1-score on the self-built rehabilitation corpus
  - [S1:p44]「BERT-BiLSTM-CRF outperforms BERT-softmax in terms of recall (R) and F1-score metrics」
- `S2_e_out_uncased` **BERT-base-cased** →outperforms→ **BERT-base-uncased** `S2_uncased`；条件：average F1-score, other hyperparameters frozen at the base values（same_paragraph）
  - [S2:p24]「The BERT-base-cased model has a linear layer on top of the output of the hidden states, and this layer functio…」
  - [S2:p24]「Finally, using the BERT-base-uncased model also slightly reduced the F1-score to 0.78」
- `S2_e_out_cited` **BERT-based tourism named entity recognition model** →outperforms→ **BiLSTM-CRF-based model (75.25% in F1-score)** `S2_cited`；条件：F1-score, compared with the authors' previous BiLSTM-CRF model (Zahra, Hidayatullah & Rani, 2022); figures as reported by S2（转述）
  - [S2:p33]「comparing our current BERT-based NER model to our previous study and experiments in developing NER model using…」

### reported_in

- （全部由脚本按清单元数据自动生成：论文—作者、实例—论文）

### supports

- `S1_e_sup1` **our model achieved the highest F1 value** →supports→ **BERT-Span model is more suitable for named entity recognition studies in rehabilitation medicine** `S1_conc`（same_paragraph）
  - [S1:p03]「our model achieved the highest F1 value for the named entity recognition task in the rehabilitation medicine c…」
  - [S1:p52]「The experimental results demonstrate that the BERT-Span model is more suitable for named entity recognition st…」
- `S1_e_sup2` **highest increase of 1.8%** →supports→ **The amount of data is still an important factor limiting the performance of the model** `S1_conc2`
  - [S1:p46]「BERT-Span has the highest increase of 1.8%. The amount of data is still an important factor limiting the perfo…」
- `S2_e_sup1` **average F1-score of 0.80** →supports→ **Travelers can get rapid recommendations using this approach based on the popularity of destinations visited in the query context** `S2_conc`
  - [S2:p36]「The model has been integrated into a travel location recommendation system with an average F1-score of 0.80. T…」
  - [S2:p03]「The model achieved an average F1-score of 0.80 and has been implemented into a traveling destination recommend…」

### uses

- `S1_e_use_bert` **BERT-Span** →uses→ **BERT** `S1_bert`
  - [S1:p44]「with the auxiliary of the pre-trained language model BERT, these models generally have better results for the …」
  - [S1:p07]「we combine the features of BERT and span to construct the BERT-Span model for the named entity recognition tas…」
- `S1_e_use_span` **BERT-Span** →uses→ **Span** `S1_span`
  - [S1:p52]「we proposed the Bert-Span model, using span tokens instead of traditional CRF sequence tokens」
- `S1_e_soft_bert` **BERT-softmax** →uses→ **BERT** `S1_bert`
  - [S1:p44]「with the auxiliary of the pre-trained language model BERT, these models generally have better results for the …」
  - [S1:p43]「BERT-softmax, bidirectional encoder representation from transformers-softmax」
- `S1_e_bbc_bert` **BERT-BiLSTM-CRF** →uses→ **BERT** `S1_bert`
  - [S1:p44]「with the auxiliary of the pre-trained language model BERT, these models generally have better results for the …」
  - [S1:p43]「BERT-BiLSTM-CRF, bidirectional encoder representation from transformers-bi-directional long short-term memory-…」
- `S2_e_use_bert` **BERT-based tourism named entity recognition model** →uses→ **BERT** `S1_bert`
  - [S2:p18]「we used a model that had been pre-trained utilizing BERT to perform the NER task」
  - [S2:p13]「develop a recommendation engine in tourism domain that is based on BERT-based NER」
- `S2_e_use_cased` **BERT-based tourism named entity recognition model** →uses→ **BERT-base-cased** `S2_cased`（indirect）
  - [S2:p20]「We also used two distinct BERT models, BERT-base-cased and BERT-base-uncased, to test our hypothesis」
  - [S2:p24]「The BERT-base-cased model has a linear layer on top of the output of the hidden states, and this layer functio…」
- `S2_e_rec` **travel location recommendation system** →uses→ **BERT-based tourism named entity recognition model** `S2_model`
  - [S2:p36]「The model has been integrated into a travel location recommendation system with an average F1-score of 0.80」
  - [S2:p13]「develop a recommendation engine in tourism domain that is based on BERT-based NER」
- `S2_e_cased_bert` **BERT-base-cased** →uses→ **BERT** `S1_bert`
  - [S2:p20]「training batch size = 4, testing batch size = 2, model = BERT-base-cased」
- `S2_e_uncased_bert` **BERT-base-uncased** →uses→ **BERT** `S1_bert`
  - [S2:p20]「We also used two distinct BERT models, BERT-base-cased and BERT-base-uncased, to test our hypothesis」

## 对齐处置

- **合并** `S2_ner` 并入 `S1_ner`（same_definition；依据：两篇对同一任务的界定一致：S1 p06“automatically extracting predefined entities”，S2 p08“assigns labels (classes) or semantic categories to words or phrases”。合并的是任务概念，不表示两篇的任务设定（语言、领域、实体类别）相同。；来源 ['PMC10495977.xml', 'PMC10773720.xml']）
- **合并** `S2_bert` 并入 `S1_bert`（same_identifier；依据：两篇都把 BERT 归于同一出处：S1 p13 与 S2 p18 均写“Devlin et al. (2018)”，S2 p09 与 S1 p43 对缩写的展开一致。合并的仅是方法概念，不涉及任一篇训练出的模型实例。；来源 ['PMC10495977.xml', 'PMC10773720.xml']）
- **合并** `S2_crf` 并入 `S1_crf`（same_definition；依据：两篇指的是同一种序列标注架构（BiLSTM 编码 + CRF 解码）：S1 p44 以此作基线，S2 p33 指作者先前用该架构训练的模型。只合并架构概念；S1 训练的 BERT-BiLSTM-CRF 与 S2 先前工作的模型是两个实例，不合并。；来源 ['PMC10495977.xml', 'PMC10773720.xml']）
- **合并** `S2_f1` 并入 `S1_f1`（same_definition；依据：指标定义相同：S2 p21 写明 F1-score 是 precision 与 recall 的调和平均，S1 p38/p44 以同一名称报告 NER 结果。合并的是指标定义；两篇的 F1 数值来自不同数据集与评测协议，不能相互比较。；来源 ['PMC10495977.xml', 'PMC10773720.xml']）
- **不合并** "S1_corpus" ↔ "S2_data"：S1 的语料是自建中文康复医学语料（收集 10,000 篇，人工标注 2,500 篇），S2 的数据是爬取的英文旅游文章（92 篇、183,507 个词元）。两者只是都被称作 dataset/corpus，不是同一数据集，样本与统计量不能拼接。
- **不合并** "S1_task" ↔ "S2_task"：同名前缀下是两个任务设定：S1 是中文康复医学 NER（六类实体，含长实体与嵌套实体），S2 是英文旅游目的地 NER（三类目的地）。二者只通过通用概念 named entity recognition 相连。
- **不合并** "S1_bertspan" ↔ "S2_model"：两个模型实例虽然都基于 BERT，但解码方式、训练数据、语言都不同，两篇之间没有同一数据集上的对比实验，不能合并也不能判定谁更好。
- **不合并** "S1_res" ↔ "S2_res"：两个 F1 结果来自不同数据集与不同评测协议（S1：自建语料、5 折交叉验证、数值仅在图中；S2：80:20 划分的测试集、平均 F1 0.80）。不得把二者合成“BERT 类方法更优”之类的跨篇结论，也不比较高低。
- **不合并** {"name": "dataset", "source_id": "S1"} ↔ {"name": "dataset", "source_id": "S2"}：通用词 dataset 在两篇正文都出现，但不指同一物理数据集；相同通用术语不等于同一对象，故不建跨篇 dataset 节点。
- **不合并** "S2_task" ↔ {"name": "tourism named entity recognition", "source_id": "S2"}：S2 p11 的 “tourism named entity recognition” 指 Vijayakrishna & Sobha (2008) 在泰米尔数据集上的被引工作（F1 80.44%），与 S2 本文的英文旅游 NER 同名但不是同一对象，未并入 S2_task。
- **不合并** "S1_bbc" ↔ {"name": "BERT-BiLSTM-CRF", "source_id": "S1"}：S1 p13 的 BERT-BiLSTM-CRF 是转述 Zhang et al. (2019) 的模型，S1 p42/p44 的 BERT-BiLSTM-CRF 是本文训练的基线；同名但不是同一模型实例，只把本文基线建成节点。
- **不合并** "S2_cited" ↔ "S1_crf"：S2 转述的被引结果（75.25% in F1-score）是某一次实验的数值，BiLSTM-CRF 是架构概念；一个是 result 实例、一个是 method 概念，类型不同，不合并，各自保留。

## 查询（在图谱上实际执行）

### Q1 S1 的 BERT-Span 直接使用了哪些方法、解决什么任务、在哪个数据集上评测、优于哪些基线？

- 类型 `neighbors`，状态 **answered**；命中节点 7、边 6
- 答案：BERT-Span 使用 BERT 和 Span，解决 rehabilitation named entity recognition，在 S1 自建康复语料上评测，并优于 BERT-softmax 与 BERT-BiLSTM-CRF。
- 边 `S1_e_addr` BERT-Span →addresses→ rehabilitation named entity recognition
- 边 `S1_e_eval_span` BERT-Span →evaluated_on→ rehabilitation corpus（self-built rehabilitation corpus, 5-fold cross-validation）
- 边 `S1_e_out_bbc` BERT-Span →outperforms→ BERT-BiLSTM-CRF（F1 gain after adding 7,500 model annotated data to the training set; common test set of 1,250 manually labeled data）
- 边 `S1_e_out_soft` BERT-Span →outperforms→ BERT-softmax（F1 value, self-built rehabilitation corpus, 5-fold cross-validation）
- 边 `S1_e_use_bert` BERT-Span →uses→ BERT
- 边 `S1_e_use_span` BERT-Span →uses→ Span
- 节点 `S1_bbc` BERT-BiLSTM-CRF（method/instance，来源 S1）
- 节点 `S1_bert` BERT（method/concept，来源 S1、S2）
- 节点 `S1_bertspan` BERT-Span（method/instance，来源 S1）
- 节点 `S1_corpus` rehabilitation corpus（dataset/instance，来源 S1）
- 节点 `S1_softmax` BERT-softmax（method/instance，来源 S1）
- 节点 `S1_span` Span（method/concept，来源 S1）
- 节点 `S1_task` rehabilitation named entity recognition（task/instance，来源 S1）
- 证据 [PMC10495977.xml:p44]「BERT-BiLSTM-CRF outperforms BERT-softmax in terms of recall (R) and F1-score metrics」
- 证据 [PMC10495977.xml:p37]「BERT-softmax and BERT-BiLSTM-CRF are the most widely used baseline models in the field of named enti…」
- 证据 [PMC10495977.xml:p13]「BERT make outstanding achievements in the field of named entity recognition (Devlin et al., 2018)」
- 证据 [PMC10495977.xml:p43]「BERT-softmax, bidirectional encoder representation from transformers-softmax」
- 证据 [PMC10773720.xml:p18]「we used a model that had been pre-trained utilizing BERT to perform the NER task」
- 证据 [PMC10773720.xml:p18]「It was introduced in Devlin et al. (2018) as a technique for pre-training deep bidirectional represe…」
- 证据 [PMC10495977.xml:p02]「we construct the BERT-Span model to complete the Chinese rehabilitation medicine named entity recogn…」
- 证据 [PMC10495977.xml:p24]「The Span model uses double sequence tagging in the decoding process」
- 证据 [PMC10495977.xml:p42]「on a self-built rehabilitation corpus for the rehabilitation named entity recognition task」
- 证据 [PMC10495977.xml:p20]「To sum up, we collects 10,000 corpora in the field of rehabilitation medicine, and marks 2,500 of th…」
- 证据 [PMC10495977.xml:p44]「BERT-BiLSTM-CRF outperforms BERT-softmax in terms of recall (R) and F1-score metrics」
- 证据 [PMC10495977.xml:p07]「Span can handle long medical entities and nested entities very well」

### Q2 两篇论文之间共享了哪些方法、任务和指标概念？

- 类型 `shared_across_sources`，状态 **answered**；命中节点 4、边 0
- 答案：共享四个概念：named entity recognition、BERT、BiLSTM-CRF、F1；共享的只有概念，没有任何数据集、模型实例或结果跨篇共享。
- 节点 `S1_bert` BERT（method/concept，来源 S1、S2）
- 节点 `S1_crf` BiLSTM-CRF（method/concept，来源 S1、S2）
- 节点 `S1_f1` F1（metric/concept，来源 S1、S2）
- 节点 `S1_ner` named entity recognition（task/concept，来源 S1、S2）
- 证据 [PMC10495977.xml:p13]「BERT make outstanding achievements in the field of named entity recognition (Devlin et al., 2018)」
- 证据 [PMC10495977.xml:p43]「BERT-softmax, bidirectional encoder representation from transformers-softmax」
- 证据 [PMC10773720.xml:p18]「we used a model that had been pre-trained utilizing BERT to perform the NER task」
- 证据 [PMC10773720.xml:p18]「It was introduced in Devlin et al. (2018) as a technique for pre-training deep bidirectional represe…」
- 证据 [PMC10495977.xml:p44]「On this basis, BiLSTM-CRF is advantageous for entity recognition compared to softmax」
- 证据 [PMC10495977.xml:p37]「BERT-softmax and BERT-BiLSTM-CRF are the most widely used baseline models in the field of named enti…」
- 证据 [PMC10773720.xml:p33]「experiments in developing NER model using BiLSTM-CRF (Zahra, Hidayatullah & Rani, 2022)」
- 证据 [PMC10773720.xml:p10]「The BiLSTM-CRF model is utilized in the biomedical arena to recognize drug names in biomedical publi…」
- 证据 [PMC10495977.xml:p03]「our model achieved the highest F1 value for the named entity recognition task in the rehabilitation …」
- 证据 [PMC10495977.xml:p44]「BERT-BiLSTM-CRF outperforms BERT-softmax in terms of recall (R) and F1-score metrics」
- 证据 [PMC10773720.xml:p21]「The F1-score is the harmonic mean of precision and recall」
- 证据 [PMC10773720.xml:p21]「The F1-score is used to assess its performance」

### Q3 S1 的 BERT-Span 与 S2 的 BERT-based tourism named entity recognition model 在图谱中有没有直接比较关系？

- 类型 `compare`，状态 **answered**；命中节点 13、边 11
- 答案：没有直接关系边：两个模型只通过共同使用的方法概念 BERT 相连，各自连接不同的任务、数据集与结果，图谱中不存在两者在同一数据集上的对比。
- 边 `S1_e_addr` BERT-Span →addresses→ rehabilitation named entity recognition
- 边 `S1_e_eval_span` BERT-Span →evaluated_on→ rehabilitation corpus（self-built rehabilitation corpus, 5-fold cross-validation）
- 边 `S1_e_out_bbc` BERT-Span →outperforms→ BERT-BiLSTM-CRF（F1 gain after adding 7,500 model annotated data to the training set; common test set of 1,250 manually labeled data）
- 边 `S1_e_out_soft` BERT-Span →outperforms→ BERT-softmax（F1 value, self-built rehabilitation corpus, 5-fold cross-validation）
- 边 `S1_e_use_bert` BERT-Span →uses→ BERT
- 边 `S1_e_use_span` BERT-Span →uses→ Span
- 边 `S2_e_addr` BERT-based tourism named entity recognition model →addresses→ tourism named entity recognition
- 边 `S2_e_eval` BERT-based tourism named entity recognition model →evaluated_on→ various tourism-related community articles and posts（80:20 train/test split of the crawled English tourism articles）
- 边 `S2_e_out_cited` BERT-based tourism named entity recognition model →outperforms→ BiLSTM-CRF-based model (75.25% in F1-score)（F1-score, compared with the authors' previous BiLSTM-CRF model (Zahra, Hidayatullah & Rani, 2022); figures as reported by S2）
- 边 `S2_e_rec` travel location recommendation system →uses→ BERT-based tourism named entity recognition model
- 边 `S2_e_use_cased` BERT-based tourism named entity recognition model →uses→ BERT-base-cased
- 节点 `S1_bbc` BERT-BiLSTM-CRF（method/instance，来源 S1）
- 节点 `S1_bert` BERT（method/concept，来源 S1、S2）
- 节点 `S1_bertspan` BERT-Span（method/instance，来源 S1）
- 节点 `S1_corpus` rehabilitation corpus（dataset/instance，来源 S1）
- 节点 `S1_softmax` BERT-softmax（method/instance，来源 S1）
- 节点 `S1_span` Span（method/concept，来源 S1）
- 节点 `S1_task` rehabilitation named entity recognition（task/instance，来源 S1）
- 节点 `S2_cased` BERT-base-cased（method/instance，来源 S2）
- 节点 `S2_cited` BiLSTM-CRF-based model (75.25% in F1-score)（result/instance，来源 S2）
- 节点 `S2_data` various tourism-related community articles and posts（dataset/instance，来源 S2）
- 节点 `S2_model` BERT-based tourism named entity recognition model（method/instance，来源 S2）
- 节点 `S2_rec` travel location recommendation system（method/instance，来源 S2）
- 节点 `S2_task` tourism named entity recognition（task/instance，来源 S2）
- 证据 [PMC10495977.xml:p44]「BERT-BiLSTM-CRF outperforms BERT-softmax in terms of recall (R) and F1-score metrics」
- 证据 [PMC10495977.xml:p37]「BERT-softmax and BERT-BiLSTM-CRF are the most widely used baseline models in the field of named enti…」
- 证据 [PMC10495977.xml:p13]「BERT make outstanding achievements in the field of named entity recognition (Devlin et al., 2018)」
- 证据 [PMC10495977.xml:p43]「BERT-softmax, bidirectional encoder representation from transformers-softmax」
- 证据 [PMC10773720.xml:p18]「we used a model that had been pre-trained utilizing BERT to perform the NER task」
- 证据 [PMC10773720.xml:p18]「It was introduced in Devlin et al. (2018) as a technique for pre-training deep bidirectional represe…」
- 证据 [PMC10495977.xml:p02]「we construct the BERT-Span model to complete the Chinese rehabilitation medicine named entity recogn…」
- 证据 [PMC10495977.xml:p24]「The Span model uses double sequence tagging in the decoding process」
- 证据 [PMC10495977.xml:p42]「on a self-built rehabilitation corpus for the rehabilitation named entity recognition task」
- 证据 [PMC10495977.xml:p20]「To sum up, we collects 10,000 corpora in the field of rehabilitation medicine, and marks 2,500 of th…」
- 证据 [PMC10495977.xml:p44]「BERT-BiLSTM-CRF outperforms BERT-softmax in terms of recall (R) and F1-score metrics」
- 证据 [PMC10495977.xml:p07]「Span can handle long medical entities and nested entities very well」

### Q4 “BERT-Span 优于 BERT-softmax”这条关系的原文证据是什么？

- 类型 `evidence_of`，状态 **answered**；命中节点 2、边 1
- 答案：证据是 S1 结论段的对比陈述，评测设置为自建康复语料上的 F1 值与 5 折交叉验证。
- 边 `S1_e_out_soft` BERT-Span →outperforms→ BERT-softmax（F1 value, self-built rehabilitation corpus, 5-fold cross-validation）
- 节点 `S1_bertspan` BERT-Span（method/instance，来源 S1）
- 节点 `S1_softmax` BERT-softmax（method/instance，来源 S1）
- 证据 [PMC10495977.xml:p02]「we construct the BERT-Span model to complete the Chinese rehabilitation medicine named entity recogn…」
- 证据 [PMC10495977.xml:p24]「The Span model uses double sequence tagging in the decoding process」
- 证据 [PMC10495977.xml:p44]「BERT-BiLSTM-CRF outperforms BERT-softmax in terms of recall (R) and F1-score metrics」
- 证据 [PMC10495977.xml:p52]「The experimental results demonstrate that the BERT-Span model is more suitable for named entity reco…」
- 证据 [PMC10495977.xml:p42]「a 5-fold cross-validation is employed」

### Q5 S1 的训练集扩充结果与 S2 的平均 F1 结果在图谱中通过什么路径相连？

- 类型 `path`，状态 **answered**；命中节点 3、边 2
- 答案：路径只经过共享的指标概念 F1：S1 的结果 measured_by F1，F1 又是 S2 结果的度量指标。这只是共用指标，不构成两个结果可比的证据。
- 边 `S1_e_m2` highest increase of 1.8% →measured_by→ F1
- 边 `S2_e_m1` average F1-score of 0.80 →measured_by→ F1
- 节点 `S1_f1` F1（metric/concept，来源 S1、S2）
- 节点 `S1_res2` highest increase of 1.8%（result/instance，来源 S1）
- 节点 `S2_res` average F1-score of 0.80（result/instance，来源 S2）
- 证据 [PMC10495977.xml:p03]「our model achieved the highest F1 value for the named entity recognition task in the rehabilitation …」
- 证据 [PMC10495977.xml:p44]「BERT-BiLSTM-CRF outperforms BERT-softmax in terms of recall (R) and F1-score metrics」
- 证据 [PMC10773720.xml:p21]「The F1-score is the harmonic mean of precision and recall」
- 证据 [PMC10773720.xml:p21]「The F1-score is used to assess its performance」
- 证据 [PMC10495977.xml:p46]「In terms of F1 metrics, BERT-softmax increases by 1.7%, BERT-BiLSTM-CRF increases by 1.37%, and BERT…」
- 证据 [PMC10773720.xml:p03]「The model achieved an average F1-score of 0.80 and has been implemented into a traveling destination…」
- 证据 [PMC10773720.xml:p24]「These hyperparameters resulting the best model with average F1-score of 0.80」
- 证据 [PMC10495977.xml:p46]「In terms of F1 metrics, BERT-softmax increases by 1.7%, BERT-BiLSTM-CRF increases by 1.37%, and BERT…」
- 证据 [PMC10773720.xml:p03]「The model achieved an average F1-score of 0.80 and has been implemented into a traveling destination…」

### Q6 图谱中与 CRF 相关的节点有哪些？

- 类型 `search`，状态 **answered**；命中节点 7、边 0
- 答案：三个节点：概念 BiLSTM-CRF、S1 的基线 BERT-BiLSTM-CRF、S2 转述的被引结果 BiLSTM-CRF-based model (75.25% in F1-score)；BERT-Span 的别名、说明与检索字段里不含 CRF，不在命中内。
- 节点 `S1_bbc` BERT-BiLSTM-CRF（method/instance，来源 S1）
- 节点 `S1_bert` BERT（method/concept，来源 S1、S2）
- 节点 `S1_crf` BiLSTM-CRF（method/concept，来源 S1、S2）
- 节点 `S1_res` our model achieved the highest F1 value（result/instance，来源 S1）
- 节点 `S1_res2` highest increase of 1.8%（result/instance，来源 S1）
- 节点 `S1_span` Span（method/concept，来源 S1）
- 节点 `S2_cited` BiLSTM-CRF-based model (75.25% in F1-score)（result/instance，来源 S2）
- 证据 [PMC10495977.xml:p44]「BERT-BiLSTM-CRF outperforms BERT-softmax in terms of recall (R) and F1-score metrics」
- 证据 [PMC10495977.xml:p37]「BERT-softmax and BERT-BiLSTM-CRF are the most widely used baseline models in the field of named enti…」
- 证据 [PMC10495977.xml:p13]「BERT make outstanding achievements in the field of named entity recognition (Devlin et al., 2018)」
- 证据 [PMC10495977.xml:p43]「BERT-softmax, bidirectional encoder representation from transformers-softmax」
- 证据 [PMC10773720.xml:p18]「we used a model that had been pre-trained utilizing BERT to perform the NER task」
- 证据 [PMC10773720.xml:p18]「It was introduced in Devlin et al. (2018) as a technique for pre-training deep bidirectional represe…」
- 证据 [PMC10495977.xml:p44]「On this basis, BiLSTM-CRF is advantageous for entity recognition compared to softmax」
- 证据 [PMC10495977.xml:p37]「BERT-softmax and BERT-BiLSTM-CRF are the most widely used baseline models in the field of named enti…」
- 证据 [PMC10773720.xml:p33]「experiments in developing NER model using BiLSTM-CRF (Zahra, Hidayatullah & Rani, 2022)」
- 证据 [PMC10773720.xml:p10]「The BiLSTM-CRF model is utilized in the biomedical arena to recognize drug names in biomedical publi…」
- 证据 [PMC10495977.xml:p03]「Compared to existing baseline models, our model achieved the highest F1 value for the named entity r…」
- 证据 [PMC10495977.xml:p46]「In terms of F1 metrics, BERT-softmax increases by 1.7%, BERT-BiLSTM-CRF increases by 1.37%, and BERT…」

### Q7 图谱中有哪些材料类（material）实体？

- 类型 `by_type`，状态 **no_result**（两篇都是文本 NER 研究，正文没有报告物理材料、样品或试剂；图谱中没有 material 类型节点。）；命中节点 0、边 0

### Q8 S1 这篇论文在图谱中登记了哪些作者？

- 类型 `neighbors`，状态 **answered**；命中节点 5、边 4
- 答案：四位作者：Jinhong Zhong、Zhanxiang Xuan、Kang Wang、Zhou Cheng（来自语料清单，非正文段落）。
- 边 `auto_author_R_S1_1` A BERT-Span model for Chinese named entity recognition in rehabilitation medicine →authored_by→ Jinhong Zhong
- 边 `auto_author_R_S1_2` A BERT-Span model for Chinese named entity recognition in rehabilitation medicine →authored_by→ Zhanxiang Xuan
- 边 `auto_author_R_S1_3` A BERT-Span model for Chinese named entity recognition in rehabilitation medicine →authored_by→ Kang Wang
- 边 `auto_author_R_S1_4` A BERT-Span model for Chinese named entity recognition in rehabilitation medicine →authored_by→ Zhou Cheng
- 节点 `P_S1` A BERT-Span model for Chinese named entity recognition in rehabilitation medicine（paper/instance，来源 S1）
- 节点 `R_S1_1` Jinhong Zhong（researcher/instance，来源 S1）
- 节点 `R_S1_2` Zhanxiang Xuan（researcher/instance，来源 S1）
- 节点 `R_S1_3` Kang Wang（researcher/instance，来源 S1）
- 节点 `R_S1_4` Zhou Cheng（researcher/instance，来源 S1）

## 不确定性

- 评测协议不同：S1 用 5 折交叉验证，S2 用 80:20 划分且超参数在测试集上调优（S2 p20）。两篇的 F1 数值不具备可比性，跨篇只能比较“用了什么方法”，不能比较“效果谁更好”。
- 两篇材料内未发现互相矛盾的陈述；S1 关于 CRF 难以处理长实体和嵌套实体的说法与 S2 报告的 BERT 优于 BiLSTM-CRF 方向一致，但分属不同数据，不构成跨篇验证。
- 合并的四个概念节点（named entity recognition、BERT、BiLSTM-CRF、F1）依据的是定义与出处一致，不代表两篇在相同条件下使用它们。

## 校验

- error 0，warning 0；机器核验项：quote_verbatim_in_paragraph、node_name_or_alias_in_evidence_per_source、paragraph_and_source_exist、relation_type_direction_endpoints、edge_evidence_from_common_source、instance_single_source、merge_basis_and_scope、same_name_collision_disposition、queries_executed_on_graph、cited_ids_in_subgraph

## 关系图（Mermaid；虚线 = 证据里两端未同句出现；完整图见 graph.svg / graph_preview.png / graph.dot）

```mermaid
graph LR
  n_S1_task["rehabilitation named entity recognition<br/><i>task/inst</i>"]
  n_S1_ner["named entity recognition<br/><i>task/conc</i>"]
  n_S1_bertspan["BERT-Span<br/><i>method/inst</i>"]
  n_S1_bert["BERT<br/><i>method/conc</i>"]
  n_S1_span["Span<br/><i>method/conc</i>"]
  n_S1_softmax["BERT-softmax<br/><i>method/inst</i>"]
  n_S1_bbc["BERT-BiLSTM-CRF<br/><i>method/inst</i>"]
  n_S1_crf["BiLSTM-CRF<br/><i>method/conc</i>"]
  n_S1_corpus["rehabilitation corpus<br/><i>dataset/inst</i>"]
  n_S1_res["our model achieved the highest F1 value<br/><i>result/inst</i>"]
  n_S1_f1["F1<br/><i>metric/conc</i>"]
  n_S1_res2["highest increase of 1.8%<br/><i>result/inst</i>"]
  n_S1_conc["BERT-Span model is more suitable for named entity recognitio<br/><i>conclusion/inst</i>"]
  n_S1_conc2["The amount of data is still an important factor limiting the<br/><i>conclusion/inst</i>"]
  n_S2_task["tourism named entity recognition<br/><i>task/inst</i>"]
  n_S2_model["BERT-based tourism named entity recognition model<br/><i>method/inst</i>"]
  n_S2_cased["BERT-base-cased<br/><i>method/inst</i>"]
  n_S2_data["various tourism-related community articles and posts<br/><i>dataset/inst</i>"]
  n_S2_uncased["BERT-base-uncased<br/><i>method/inst</i>"]
  n_S2_res["average F1-score of 0.80<br/><i>result/inst</i>"]
  n_S2_res_lr["F1-score is degraded to 0.61 and 0.29<br/><i>result/inst</i>"]
  n_S2_cited["BiLSTM-CRF-based model (75.25% in F1-score)<br/><i>result/inst</i>"]
  n_S2_rec["travel location recommendation system<br/><i>method/inst</i>"]
  n_S2_conc["Travelers can get rapid recommendations using this approach <br/><i>conclusion/inst</i>"]
  n_S1_task -->|instance_of| n_S1_ner
  n_S1_bertspan -->|addresses| n_S1_task
  n_S1_bertspan -->|uses| n_S1_bert
  n_S1_bertspan -->|uses| n_S1_span
  n_S1_softmax -->|uses| n_S1_bert
  n_S1_bbc -->|uses| n_S1_bert
  n_S1_bbc -->|instance_of| n_S1_crf
  n_S1_bertspan -->|evaluated_on| n_S1_corpus
  n_S1_softmax -->|evaluated_on| n_S1_corpus
  n_S1_bbc -->|evaluated_on| n_S1_corpus
  n_S1_bertspan -->|outperforms| n_S1_softmax
  n_S1_bertspan -->|outperforms| n_S1_bbc
  n_S1_bbc -->|outperforms| n_S1_softmax
  n_S1_res -->|measured_by| n_S1_f1
  n_S1_res2 -->|measured_by| n_S1_f1
  n_S1_res -->|supports| n_S1_conc
  n_S1_res2 -->|supports| n_S1_conc2
  n_S2_task -->|instance_of| n_S1_ner
  n_S2_model -->|addresses| n_S2_task
  n_S2_model -->|uses| n_S1_bert
  n_S2_model -.->|uses| n_S2_cased
  n_S2_model -->|evaluated_on| n_S2_data
  n_S2_cased -->|outperforms| n_S2_uncased
  n_S2_res -->|measured_by| n_S1_f1
  n_S2_res_lr -->|measured_by| n_S1_f1
  n_S2_model -->|outperforms| n_S2_cited
  n_S2_rec -->|uses| n_S2_model
  n_S2_res -->|supports| n_S2_conc
  n_S2_cased -->|uses| n_S1_bert
  n_S2_uncased -->|uses| n_S1_bert
```
