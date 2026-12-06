import { useCallback, useEffect, useRef, useState } from "react";
import { FileText, Files, UploadCloud, Search, Trash2, CheckCircle2, AlertCircle, ShieldCheck, ScanText, ChevronDown, ChevronUp, Image as ImageIcon, GitCompareArrows, Download } from "lucide-react";

type DocumentItem = { id: string; original_filename: string; size_bytes: number; page_count: number; status: string; extraction_status: string; created_at: string; sha256: string };
type Block = { type: string; text: string; bbox: number[]; source: string; confidence: number | null; metadata: Record<string, unknown> };
type Page = { id: string; page_number: number; page_type: string; extracted_text: string; blocks: Block[]; word_count: number; character_count: number; image_coverage: number; ocr_status: string; ocr_engine: string | null; warnings: string[] };
type Extraction = { status: string; page_count: number; extracted_pages: number; total_words: number; pages: Page[]; warnings: string[] };
type Answer = { answer: string; insufficient_evidence: boolean; confidence: string; citations: { page_number: number; excerpt: string; score: number; source_type: string }[] };
type Comparison = { comparison_id: string; documents: { before: { id: string; filename: string }; after: { id: string; filename: string } }; summary: Record<string, number>; text_changes: any[]; table_changes: any[]; section_changes: any[]; limitations: string[] };
const API = import.meta.env.VITE_API_URL ?? "http://localhost:8000";
const apiFetch = (input: RequestInfo | URL, init: RequestInit = {}) => {
  const headers = new Headers(init.headers || {});
  const token = sessionStorage.getItem("mdi_api_token");
  if (token) headers.set("Authorization", "Bearer " + token);
  return fetch(input, { ...init, headers });
};
const formatSize = (bytes: number) => bytes < 1024 ? bytes + " B" : bytes < 1048576 ? (bytes / 1024).toFixed(1) + " KB" : (bytes / 1048576).toFixed(1) + " MB";
const label = (value: string) => value.replaceAll("_", " ").replace(/\b\w/g, letter => letter.toUpperCase());

export default function App() {
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [message, setMessage] = useState("");
  const [needsAuth, setNeedsAuth] = useState(false);
  const [tokenInput, setTokenInput] = useState("");
  const [query, setQuery] = useState("");
  const [extracting, setExtracting] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [previews, setPreviews] = useState<Record<string, Extraction>>({});
  const [questions, setQuestions] = useState<Record<string, string>>({});
  const [answers, setAnswers] = useState<Record<string, Answer>>({});
  const [asking, setAsking] = useState<string | null>(null);
  const [compareBefore, setCompareBefore] = useState("");
  const [compareAfter, setCompareAfter] = useState("");
  const [comparison, setComparison] = useState<Comparison | null>(null);
  const [comparing, setComparing] = useState(false);
  const [selectedChanges, setSelectedChanges] = useState<string[]>([]);
  const [exporting, setExporting] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const loadDocuments = useCallback(async () => {
    try {
      const response = await apiFetch(API + "/api/v1/documents");
      if (response.status === 401) { setNeedsAuth(true); throw new Error("Enter the workspace access token to continue."); }
      if (!response.ok) throw new Error("Could not load your document library.");
      setDocuments((await response.json()).items);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "The API is unavailable.");
    } finally { setLoading(false); }
  }, []);

  useEffect(() => { void loadDocuments(); }, [loadDocuments]);

  const submitAccessToken = (event: React.FormEvent) => {
    event.preventDefault();
    const value = tokenInput.trim();
    if (value.length < 32) { setMessage("The access token must contain at least 32 characters."); return; }
    sessionStorage.setItem("mdi_api_token", value);
    setTokenInput("");
    setNeedsAuth(false);
    setLoading(true);
    setMessage("");
    void loadDocuments();
  };

  const clearAccessToken = () => {
    sessionStorage.removeItem("mdi_api_token");
    setTokenInput("");
    setDocuments([]);
    setNeedsAuth(true);
    setMessage("Workspace access token cleared.");
  };

  const uploadFile = async (file?: File) => {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".pdf")) { setMessage("Only PDF files are supported."); return; }
    setUploading(true); setMessage("");
    const body = new FormData(); body.append("file", file);
    try {
      const response = await apiFetch(API + "/api/v1/documents", { method: "POST", body });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Upload failed.");
      setDocuments(current => [data, ...current]);
      setMessage("Document validated and safely stored.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Upload failed. Check the API connection.");
    } finally {
      setUploading(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  };

  const extractDocument = async (document: DocumentItem) => {
    setExtracting(document.id); setMessage("");
    try {
      const queued = await apiFetch(API + "/api/v1/documents/" + document.id + "/extract/jobs?use_ocr=true", { method: "POST" });
      const job = await queued.json();
      if (!queued.ok) throw new Error(job.detail || "Could not queue document extraction.");
      let extraction: Extraction | null = null;
      for (let attempt = 0; attempt < 900; attempt++) {
        await new Promise(resolve => setTimeout(resolve, 1000));
        const statusResponse = await apiFetch(API + "/api/v1/jobs/" + job.id);
        const current = await statusResponse.json();
        if (!statusResponse.ok) throw new Error(current.detail || "Could not read extraction job status.");
        if (current.status === "failed") throw new Error(current.error || "Document extraction failed.");
        if (current.status === "completed") {
          const response = await apiFetch(API + "/api/v1/documents/" + document.id + "/extraction");
          const data = await response.json();
          if (!response.ok) throw new Error(data.detail || "Extraction result could not be loaded.");
          extraction = data;
          break;
        }
      }
      if (!extraction) throw new Error("Extraction is still running. Check the document again shortly.");
      setPreviews(current => ({ ...current, [document.id]: extraction! }));
      setExpanded(document.id);
      setDocuments(current => current.map(item => item.id === document.id ? { ...item, status: "extracted", extraction_status: extraction!.status } : item));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Extraction failed.");
    } finally { setExtracting(null); }
  };

  const openPreview = async (document: DocumentItem) => {
    if (expanded === document.id) { setExpanded(null); return; }
    setExpanded(document.id);
    if (previews[document.id]) return;
    try {
      const response = await apiFetch(API + "/api/v1/documents/" + document.id + "/extraction");
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "This document has not been extracted yet.");
      setPreviews(current => ({ ...current, [document.id]: data }));
    } catch (error) {
      setExpanded(null);
      setMessage(error instanceof Error ? error.message : "Could not load extraction preview.");
    }
  };

  const removeDocument = async (id: string) => {
    try {
      const response = await apiFetch(API + "/api/v1/documents/" + id, { method: "DELETE" });
      if (!response.ok) throw new Error("Could not delete this document.");
      setDocuments(current => current.filter(item => item.id !== id));
      setPreviews(current => { const next = { ...current }; delete next[id]; return next; });
      if (expanded === id) setExpanded(null);
      setMessage("Document and its extracted page data deleted.");
    } catch (error) { setMessage(error instanceof Error ? error.message : "Delete failed."); }
  };

  const askDocument = async (document: DocumentItem) => {
    const question = (questions[document.id] || "").trim();
    if (question.length < 3) { setMessage("Enter a question with at least three characters."); return; }
    setAsking(document.id); setMessage("");
    try {
      const indexed = await apiFetch(API + "/api/v1/documents/" + document.id + "/index", { method: "POST" });
      if (!indexed.ok) { const data = await indexed.json(); throw new Error(data.detail || "Indexing failed."); }
      const response = await apiFetch(API + "/api/v1/documents/" + document.id + "/ask", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question, limit: 5 })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not answer this question.");
      setAnswers(current => ({ ...current, [document.id]: data }));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Question answering failed.");
    } finally { setAsking(null); }
  };

  const compareDocuments = async () => {
    if (!compareBefore || !compareAfter || compareBefore === compareAfter) {
      setMessage("Choose two different documents to compare."); return;
    }
    setComparing(true); setComparison(null); setSelectedChanges([]);
    try {
      const response = await apiFetch(API + "/api/v1/documents/" + compareBefore + "/compare/" + compareAfter, { method: "POST" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Comparison failed. Extract both documents first.");
      setComparison(data);
      setSelectedChanges([...data.text_changes, ...data.table_changes, ...data.section_changes].map((item: any) => item.id));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Comparison failed.");
    } finally { setComparing(false); }
  };

  const exportComparison = async (format: "json" | "csv" | "markdown") => {
    if (!comparison) return;
    setExporting(true);
    try {
      const response = await apiFetch(API + "/api/v1/documents/" + compareBefore + "/compare/" + compareAfter + "/export", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ format, change_ids: selectedChanges })
      });
      if (!response.ok) { const data = await response.json(); throw new Error(data.detail || "Export failed."); }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url; anchor.download = "document-comparison." + (format === "markdown" ? "md" : format);
      anchor.click(); URL.revokeObjectURL(url);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Export failed.");
    } finally { setExporting(false); }
  };

  const toggleChange = (id: string) => setSelectedChanges(current =>
    current.includes(id) ? current.filter(item => item !== id) : [...current, id]
  );

  const visible = documents.filter(item => item.original_filename.toLowerCase().includes(query.toLowerCase()));

  return <div className="app-shell">
    <aside className="sidebar">
      <a className="brand" href="#"><span className="brand-mark"><Files size={19}/></span>papertrail<span className="brand-period">.</span></a>
      <div className="workspace-label">WORKSPACE</div>
      <nav><a className="nav-item active" href="#"><Files size={17}/> Document library <span className="nav-count">{documents.length}</span></a><a className="nav-item muted" href="#comparison"><GitCompareArrows size={17}/> Compare & export <span className="soon">PHASE 6</span></a></nav>
      <div className="sidebar-bottom"><div className="privacy-card"><ShieldCheck size={17}/><div><strong>Your files stay yours</strong><span>Private local storage</span></div></div><div className="version">SECURE WORKSPACE <span>•</span> v0.6.0</div></div>
    </aside>
    <main className="main-content">
      <header className="topbar"><div className="breadcrumb">Workspace <span>/</span> <strong>Document library</strong></div><div className="topbar-right"><span className="status-dot"/> Local workspace</div></header>
      <section className="page-heading"><div><div className="eyebrow">YOUR KNOWLEDGE, ORGANIZED</div><h1>Document library</h1><p className="subtitle">Bring your documents together. Make the details easier to find.</p></div><div className="heading-meta"><FileText size={16}/> {documents.length} documents stored</div></section>
      <section className="upload-panel" id="upload">
        <div className="upload-copy"><div className="upload-icon"><UploadCloud size={23}/></div><div><h2>Start with a document</h2><p>Upload a PDF to add it to your private workspace.</p><div className="upload-hint"><span>PDF only</span><i/> Up to 50 MB <i/> Maximum 500 pages</div></div></div>
        <div className="upload-action"><input ref={inputRef} type="file" accept="application/pdf,.pdf" hidden onChange={event => void uploadFile(event.target.files?.[0])}/><button className="primary-button" disabled={uploading} onClick={() => inputRef.current?.click()}>{uploading ? <><span className="spinner"/> Uploading</> : <><UploadCloud size={16}/> Upload PDF</>}</button><span className="action-note">Files are validated before storage</span></div>
      </section>
      {needsAuth && <section className="access-panel">
        <div className="eyebrow">PROTECTED WORKSPACE</div><h2>Workspace access</h2>
        <p>Enter the bearer token configured by the workspace administrator. It is held only for this browser session.</p>
        <form onSubmit={submitAccessToken}><input type="password" autoComplete="off" value={tokenInput} onChange={event => setTokenInput(event.target.value)} placeholder="Workspace access token" aria-label="Workspace access token"/><button className="primary-button" type="submit">Unlock workspace</button></form>
      </section>}
      {!needsAuth && sessionStorage.getItem("mdi_api_token") && <button className="access-lock" onClick={clearAccessToken}><ShieldCheck size={13}/> Lock workspace</button>}
      {message && <div className="notice" role="status"><AlertCircle size={16}/><span>{message}</span><button onClick={() => setMessage("")} aria-label="Dismiss">×</button></div>}
      <section className="comparison-section" id="comparison">
        <div className="section-heading"><div><div className="eyebrow">VERSION REVIEW</div><h2>Compare documents</h2></div><span className="comparison-caption">Review what changed, with page-level evidence</span></div>
        <div className="compare-controls">
          <label>Earlier version<select value={compareBefore} onChange={event => setCompareBefore(event.target.value)}><option value="">Choose a document</option>{documents.map(item => <option key={item.id} value={item.id}>{item.original_filename}</option>)}</select></label>
          <GitCompareArrows size={18}/>
          <label>Later version<select value={compareAfter} onChange={event => setCompareAfter(event.target.value)}><option value="">Choose a document</option>{documents.map(item => <option key={item.id} value={item.id}>{item.original_filename}</option>)}</select></label>
          <button className="primary-button" disabled={comparing || !compareBefore || !compareAfter} onClick={() => void compareDocuments()}>{comparing ? <><span className="spinner"/> Comparing</> : <><GitCompareArrows size={15}/> Compare</>}</button>
        </div>
        {comparison && <div className="comparison-results">
          <div className="comparison-summary">
            <div><strong>{comparison.documents.before.filename}</strong><span>Earlier version</span></div>
            <div className="comparison-arrow">→</div>
            <div><strong>{comparison.documents.after.filename}</strong><span>Later version</span></div>
            <div className="comparison-count"><strong>{comparison.summary.total_changes}</strong><span>Detected changes</span></div>
          </div>
          <div className="comparison-metrics">
            <span>{comparison.summary.text_changes} text changes</span><span>{comparison.summary.table_changes} table changes</span><span>{comparison.summary.section_changes} section changes</span>
            <span>{comparison.summary.added} added</span><span>{comparison.summary.removed} removed</span><span>{comparison.summary.modified} modified</span>
          </div>
          <div className="comparison-toolbar"><strong>Export evidence</strong><span>{selectedChanges.length} selected</span><div><button onClick={() => void exportComparison("json")} disabled={exporting}><Download size={13}/> JSON</button><button onClick={() => void exportComparison("csv")} disabled={exporting}><Download size={13}/> CSV</button><button onClick={() => void exportComparison("markdown")} disabled={exporting}><Download size={13}/> Markdown</button></div></div>
          {(["text_changes", "table_changes", "section_changes"] as const).map(group => <div className="change-group" key={group}>
            <h3>{label(group)} <span>{comparison[group].length}</span></h3>
            {comparison[group].length === 0 ? <p className="no-changes">No changes detected.</p> : comparison[group].map((item: any) => <label className="change-item" key={item.id}>
              <input type="checkbox" checked={selectedChanges.includes(item.id)} onChange={() => toggleChange(item.id)}/>
              <div><div className="change-title"><strong>{item.title_after || item.title_before || (group === "table_changes" ? "Table " + (item.table_index + 1) : "Page " + (item.page_number_after || item.page_number_before))}</strong><span className={"change-kind " + item.kind}>{item.kind}</span></div>
                {group === "text_changes" && <div className="diff-pair"><span>{(item.before || []).join(" ") || "No previous text"}</span><span>{(item.after || []).join(" ") || "No new text"}</span></div>}
                {group === "table_changes" && <div className="diff-pair"><span>{(item.cells || []).map((cell: any) => "R" + cell.row + " C" + cell.column + ": " + (cell.before ?? "∅")).join(" · ") || "Table added or removed"}</span><span>{(item.cells || []).map((cell: any) => "R" + cell.row + " C" + cell.column + ": " + (cell.after ?? "∅")).join(" · ") || "Table added or removed"}</span></div>}
                {group === "section_changes" && <div className="diff-pair"><span>{item.text_before || "Section not present"}</span><span>{item.text_after || "Section not present"}</span></div>}
                <small>Pages: {item.page_number_before || (item.pages_before || []).join(", ") || "—"} → {item.page_number_after || (item.pages_after || []).join(", ") || "—"} · {item.id}</small>
              </div>
            </label>)}
          </div>)}
          <div className="comparison-limitations">{comparison.limitations.map((item, index) => <p key={index}><AlertCircle size={13}/>{item}</p>)}</div>
        </div>}
      </section>
      <section className="library-section">
        <div className="section-heading"><div><div className="eyebrow">YOUR COLLECTION</div><h2>All documents <span>{documents.length}</span></h2></div><label className="search-box"><Search size={16}/><input value={query} onChange={event => setQuery(event.target.value)} placeholder="Search documents"/></label></div>
        <div className="document-table"><div className="table-head"><span>DOCUMENT</span><span>PAGES</span><span>FILE SIZE</span><span>STATUS</span><span/></div>
          {loading ? <div className="empty-state"><span className="spinner dark"/> Loading your library…</div> : visible.length === 0 ? <div className="empty-state"><div className="empty-icon"><FileText size={22}/></div><strong>{query ? "No matching documents" : "Your library is ready"}</strong><span>{query ? "Try another search term." : "Upload your first PDF and it will appear here."}</span>{!query && <button className="text-button" onClick={() => inputRef.current?.click()}>Choose a PDF ↗</button>}</div> : visible.map(document => <div className="document-entry" key={document.id}>
            <div className="document-row"><div className="document-name"><span className="pdf-icon"><FileText size={18}/></span><div><strong>{document.original_filename}</strong><small>Added {new Date(document.created_at).toLocaleDateString()}</small></div></div><span className="table-value">{document.page_count}</span><span className="table-value">{formatSize(document.size_bytes)}</span><span className={"status-pill " + (document.extraction_status?.startsWith("completed") ? "processed" : "")}><CheckCircle2 size={14}/> {document.extraction_status?.startsWith("completed") ? "Extracted" : "Stored"}</span><button className="icon-button" onClick={() => void removeDocument(document.id)} aria-label={"Delete " + document.original_filename} title="Delete document"><Trash2 size={16}/></button></div>
            <div className="document-actions"><button className="text-button" disabled={extracting === document.id} onClick={() => void extractDocument(document)}>{extracting === document.id ? <><span className="spinner dark"/> Extracting pages…</> : <><ScanText size={14}/> Extract & preview</>}</button>{previews[document.id] && <button className="text-button secondary" onClick={() => void openPreview(document)}>{expanded === document.id ? <><ChevronUp size={14}/> Hide preview</> : <><ChevronDown size={14}/> View preview</>}</button>}</div>
            {previews[document.id] && <div className="qa-panel">
              <div><strong>Ask this document</strong><span>Answers are grounded in extracted passages and page citations.</span></div>
              <div className="qa-input"><input value={questions[document.id] || ""} onChange={event => setQuestions(current => ({ ...current, [document.id]: event.target.value }))} onKeyDown={event => { if (event.key === "Enter") void askDocument(document); }} placeholder="Ask a question about this PDF…"/><button disabled={asking === document.id} onClick={() => void askDocument(document)}>{asking === document.id ? "Searching…" : "Ask"}</button></div>
              {answers[document.id] && <div className="qa-answer"><div className="qa-answer-heading"><strong>{answers[document.id].insufficient_evidence ? "Not enough evidence" : "Evidence-backed response"}</strong><span>{label(answers[document.id].confidence)} confidence</span></div><p>{answers[document.id].answer}</p>{answers[document.id].citations.map((citation, index) => <div className="qa-citation" key={index}><strong>Page {citation.page_number}</strong><span>{citation.excerpt}</span></div>)}</div>}
            </div>}
            {expanded === document.id && previews[document.id] && <div className="extraction-preview">
              <div className="preview-summary"><div><strong>Extraction results</strong><span>{previews[document.id].extracted_pages} pages · {previews[document.id].total_words.toLocaleString()} words</span></div><span className="preview-state">{label(previews[document.id].status)}</span></div>
              {previews[document.id].warnings.length > 0 && <div className="preview-warning"><AlertCircle size={14}/>{previews[document.id].warnings.join(" ")}</div>}
              {previews[document.id].pages.map(page => <article className="page-preview" key={page.id}>
                <div className="page-preview-heading"><strong>Page {page.page_number}</strong><div><span>{label(page.page_type)}</span><span>{page.word_count} words</span><span>{page.ocr_status === "completed" ? "OCR: " + (page.ocr_engine || "complete") : label(page.ocr_status)}</span></div></div>
                <div className="page-metrics"><span>{page.character_count} characters</span><span>{Math.round(page.image_coverage * 100)}% image coverage</span></div>
                {page.extracted_text ? <pre className="extracted-text">{page.extracted_text}</pre> : <div className="no-page-text">No text detected on this page.</div>}
                {page.blocks.length > 0 && <div className="block-list"><strong>Detected content blocks ({page.blocks.length})</strong>{page.blocks.map((block, index) => <div className="content-block" key={index}><span className="block-type">{block.type === "figure" || block.type === "chart" ? <ImageIcon size={13}/> : <FileText size={13}/>} {label(block.type)}</span><span className="block-source">{label(block.source)}{block.confidence !== null ? " · " + Math.round(block.confidence) + "% confidence" : ""}</span>{block.text && <p>{block.text}</p>}{block.type === "table" && Array.isArray(block.metadata.rows) && <div className="structured-table"><table><tbody>{(block.metadata.rows as string[][]).map((row, rowIndex) => <tr key={rowIndex}>{row.map((cell, cellIndex) => rowIndex === 0 ? <th key={cellIndex}>{cell}</th> : <td key={cellIndex}>{cell}</td>)}</tr>)}</tbody></table></div>}{(block.type === "figure" || block.type === "chart") && <img className="visual-crop" loading="lazy" alt={block.type === "chart" ? "Detected chart region" : "Extracted visual region"} src={API + "/api/v1/documents/" + document.id + "/pages/" + page.page_number + "/visuals/" + index}/>}{typeof block.metadata.visual_kind === "string" && <small>Visual classification: {block.metadata.visual_kind}{typeof block.metadata.chart_candidate_score === "number" ? " · candidate score " + block.metadata.chart_candidate_score : ""}</small>}<small>Bounds: {block.bbox.map(value => Math.round(value)).join(", ")}</small></div>)}</div>}
                {page.warnings.map((warning, index) => <div className="preview-warning" key={index}><AlertCircle size={13}/>{warning}</div>)}
              </article>)}
            </div>}
          </div> )}
        </div>
        <div className="table-footer"><span>Showing {visible.length} of {documents.length} documents</span><span>Page-aware text extraction and OCR enabled</span></div>
      </section>
      <footer className="page-footer"><span>Papertrail is an early-stage document intelligence workspace.</span><span>Built for clarity, backed by evidence.</span></footer>
    </main>
  </div>;
}
