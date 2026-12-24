export interface FileBundle {
  names: string[];
  text: string;
}

export async function readFiles(fileList: FileList | File[]): Promise<FileBundle | null> {
  const files = Array.from(fileList).filter(
    (f) => /\.(js|mjs|txt)$/i.test(f.name) ||
      f.type.indexOf("javascript") !== -1 ||
      f.type.indexOf("text") !== -1
  );
  if (!files.length) return null;
  const texts = await Promise.all(files.map((f) => f.text()));
  return { names: files.map((f) => f.name), text: texts.join("\n;\n") };
}

export function downloadText(filename: string, text: string, mime = "text/javascript"): void {
  const blob = new Blob([text], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}
