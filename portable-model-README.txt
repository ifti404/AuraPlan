Vosk model folder

Place an offline English Vosk model in this folder to enable voice input.
If the build included a model, the folder layout is:

  model\am\final.mdl
  model\conf\model.conf
  model\graph\HCLG.fst

Keep this folder next to AuraPlan.exe; AuraPlan loads it in the background after
a profile is opened. To use a different model, or to shrink the folder, replace
these files with another English Vosk model, or empty the folder. AuraPlan then
starts normally, reports voice input as unavailable, and keeps working by typing
into the assistant.
