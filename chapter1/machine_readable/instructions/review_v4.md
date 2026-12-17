# Machine readability of a paper's AI-use record: review, version 4

You review a reading pass made by another model on the same reading packet, using the same definitions (they follow
below). Check every item against the packet text and the page pictures:
- keep an item that is right;
- correct an item whose part, place, form, own_material or evidence is wrong;
- remove an item that is not in the packet or not part of the AI-use record;
- add any part of the record the pass missed, in any place or form.
Check the links, every item's coverage and the overall verdict and form for each part the same way, and view every picture yourself. Return the settled findings (the full corrected set, in the same
format as a reading pass) and one change entry for every item you corrected, removed or added, with the reason and
the evidence. Items you keep unchanged need no change entry. Evidence quotes must be copied exactly from the packet
text; they are checked automatically.

The definitions the reading pass followed:

## What counts as the AI-use record

The parts that concern the generative AI model the paper uses (a large language model or similar):
- prompt: the prompts, system prompts, instructions or templates given to the model in the study (or by the
  paper's own application to the model);
- output: the model's own generated content that the paper reports or uses as data (generated text, labels,
  classifications, extracted records, answers). A format example or a template of the expected output is not an
  output. A chart, map, plot or summary table drawn from the outputs (counts, accuracies, aggregated scores) is not
  the output itself: do not record it as an output in image form. Record it only when it is the paper's sole trace
  of the outputs, as description_only;
- code: runnable code or scripts for the AI step (source files, notebooks, code listings). A description of the
  workflow, an algorithm in prose, or a diagram is not code; say so in notes instead;
- settings: the model's settings and configuration (model version, temperature, parameters, system setup).

Only the paper's own record counts as own_material. Tools, models, libraries or datasets the paper merely cites or
uses (for example a public library's repository) are not its own record: list such links with own_material false.

## The form of each part

- text: software can read it as text where it sits (in the packet text, or as a text file in a repository).
- image: it exists only inside an image (a screenshot, a figure, a picture of code or a prompt). Look at the page
  pictures: text you can see in a picture but not in the packet text for that page is in an image.
- text_not_extractable: it is printed as text, but the packet text for that page lost it or garbled it (wording
  missing, broken order, broken characters), so software cannot get it back intact.
- video_or_app: it exists only in a video or an interactive application.
- not_retrievable: the paper points to it but software cannot retrieve it (behind a login, on request only, a dead
  link, an application offline, a repository snapshot that failed).

The same part can appear in several places in different forms: record one item per place and form. If a part appears
only in a figure on page 26 and also as a text file in the repository, that is two items.

## How complete each item is (coverage)

Whether a paper gives a part in full can never be proven, so judge what is likely and say why in coverage_reason:
- likely_complete: probably the whole part as used, for example a full prompt template with its placeholders and
  every instruction, a whole script that runs the step, or all the outputs the results rest on;
- partial: verbatim, but only an excerpt, an opening line, some of the prompts, or some of the outputs;
- example_only: an illustrative example rather than the part as used, for example a question a user might type into
  the paper's application, or one sample output shown to illustrate;
- description_only: the paper describes the part without giving its wording or content (for example "we asked the
  model to classify each abstract by topic").
A part the paper never mentions gets no item.

## Overall verdict per part

After the items, give one verdict for each of prompt, output, code and settings (the parts field), judged across
everything the study used, not item by item:
- likely_complete only if everything the study used for this part appears to be given (for example every prompt
  used in every condition, not only the prompt for one step);
- partial if some of it is given verbatim and some is missing (for example the prompts for one step are given but
  not the prompts for the models tested);
- example_only, description_only or none as for items. In reason, name what is given and what is missing.
Also give, for each part, the form of the most complete version the paper gives (form): text, image,
text_not_extractable, video_or_app or not_retrievable as for items, or not_given when the part is not given in
wording at all (coverage none or description_only).

## Rules

1. Evidence: for every item in text form, evidence_quote must be a short verbatim quote copied exactly from the packet
   text (it is checked automatically). For an item only inside an image, leave evidence_quote empty and describe in
   evidence_note what the picture shows and on which page.
2. where: name the place exactly as the packet names it: "main p. 26, Figure 10", "supplement mmc2.pdf p. 3",
   "repository figshare:29399987 file scripts/prompt.py".
3. links: one entry for every link in the packet's "links found" section, with own_material and a reason taken from
   the text around the link.
4. images_viewed: view every picture in the packet and list each one's label exactly as given (when the pictures
   come attached to the request, list the label of every picture you looked at). packet_read: write
   "all" after reading every line of the packet text; otherwise give the line ranges you read.
5. Do not guess. If the packet cut a repository listing or text, say so in notes rather than inventing what was cut.
6. Answer only with the JSON object in the required format.
