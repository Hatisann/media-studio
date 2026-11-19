function getClientInfo() {
  return {
    name: "AI Media Studio - Import Script as Lyrics",
    category: "AI Media Studio",
    author: "AI Media Studio",
    versionNumber: 1,
    minEditorVersion: 0
  };
}

function main() {
  var text = SV.getHostClipboard();
  if (!text || !text.replace(/\s/g, "")) {
    SV.showMessageBox("AI Media Studio", "先に台本をコピーしてください。");
    SV.finish();
    return;
  }

  if (text.length > 5000) {
    SV.showMessageBox("AI Media Studio", "台本は5,000文字以内にしてください。");
    SV.finish();
    return;
  }

  var project = SV.getProject();
  if (!project || project.getNumTracks() < 1) {
    SV.showMessageBox("AI Media Studio", "SynthVでプロジェクトとトラックを開いてください。");
    SV.finish();
    return;
  }

  var group = SV.create("NoteGroup");
  var reference = SV.create("NoteGroupReference");
  group.setName("AI Media Studio Script");
  project.addNoteGroup(group, 0);
  reference.setTarget(group);
  project.getTrack(0).addGroupReference(reference);

  var interval = SV.QUARTER / 2;
  var onset = 0;
  var added = 0;
  var characters = text.split("");
  for (var i = 0; i < characters.length; i++) {
    var character = characters[i];
    if (/\s/.test(character)) {
      onset += interval;
      continue;
    }
    if (/[、。，．！？!?.,:;「」『』（）()\[\]【】—…・]/.test(character)) {
      onset += interval * 2;
      continue;
    }

    var note = SV.create("Note");
    note.setTimeRange(onset, interval);
    note.setPitch(60);
    note.setLyrics(character);
    group.addNote(note);
    onset += interval;
    added++;
  }

  SV.showMessageBox(
    "AI Media Studio",
    added + "個の歌詞ノートを追加しました。\n" +
      "先頭トラックの声と言語設定を確認し、音程・長さを調整してから再生/書き出ししてください。"
  );
  SV.finish();
}
