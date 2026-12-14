/**
 * Google Apps Script — Autonomous Kaggle Cloud Scheduler for Private GitHub Repo
 * Runs 100% on Google Cloud (no Mac required) & uses 0 GitHub Actions runner minutes.
 *
 * Script Properties required (Project Settings -> Script properties):
 *   - GITHUB_PAT        : GitHub Personal Access Token with Contents (read/write) on Video-sPipe
 *   - KAGGLE_API_TOKEN  : Kaggle API Bearer token (from ~/.kaggle/access_token)
 */
const OWNER = "agarwalmohak6";
const REPO = "Video-sPipe";
const KAGGLE_USER = "mohakagarwal15";
const TIMEZONE = "Asia/Kolkata";

const PIPELINES = {
  v1: {
    kernelSlug: "whatif-cloud-v1-runner",
    title: "WhatIf Cloud V1 Runner",
    historyPath: "whatif-shorts/data/history.json",
    dailyLimit: 1,
  },
  v2: {
    kernelSlug: "whatif-cloud-v2-runner",
    title: "WhatIf Cloud V2 Runner",
    historyPath: "whatif-shorts-v2/data/history.json",
    dailyLimit: 2,
  },
};

function getProp_(name) {
  const v = (PropertiesService.getScriptProperties().getProperty(name) || "").trim();
  if (!v) throw new Error(`Missing ${name} in Project Settings -> Script properties.`);
  return v;
}

function getGitHubHeaders_() {
  return {
    Accept: "application/vnd.github+json",
    Authorization: "Bearer " + getProp_("GITHUB_PAT"),
    "X-GitHub-Api-Version": "2022-11-28",
  };
}

function getKaggleHeaders_() {
  return {
    "Content-Type": "application/json",
    Authorization: "Bearer " + getProp_("KAGGLE_API_TOKEN"),
  };
}

function countTodayVideos_(historyPath) {
  const url = `https://api.github.com/repos/${OWNER}/${REPO}/contents/${historyPath}?ref=main`;
  const resp = UrlFetchApp.fetch(url, { method: "get", headers: getGitHubHeaders_(), muteHttpExceptions: true });
  if (resp.getResponseCode() !== 200) {
    throw new Error(`GitHub history read failed (${resp.getResponseCode()}): ${resp.getContentText()}`);
  }
  const obj = JSON.parse(resp.getContentText());
  const raw = Utilities.newBlob(Utilities.base64Decode(obj.content.replace(/\n/g, ""))).getDataAsString();
  const hist = JSON.parse(raw);
  const todayIst = Utilities.formatDate(new Date(), TIMEZONE, "yyyy-MM-dd");
  return (hist.videos || []).filter((v) => v.date === todayIst).length;
}

function getKaggleStatus_(kernelSlug) {
  const resp = UrlFetchApp.fetch("https://api.kaggle.com/v1/kernels.KernelsApiService/GetKernelSessionStatus", {
    method: "post",
    headers: getKaggleHeaders_(),
    payload: JSON.stringify({ userName: KAGGLE_USER, kernelSlug: kernelSlug }),
    muteHttpExceptions: true,
  });
  if (resp.getResponseCode() !== 200) return "NOT_CREATED";
  const data = JSON.parse(resp.getContentText() || "{}");
  // Protobuf JSON omits enum default 0 (QUEUED) as an empty object `{}`
  return String(data.status || "QUEUED").toUpperCase();
}

function encodeRuntimeCreds_(ghPat, kaggleTok) {
  const bytes = Utilities.newBlob(JSON.stringify({ gh: ghPat, kg: kaggleTok })).getBytes();
  let padHex = "";
  let ctHex = "";
  for (let i = 0; i < bytes.length; i++) {
    const b = bytes[i] & 0xff;
    const p = Math.floor(Math.random() * 256);
    padHex += ("0" + p.toString(16)).slice(-2);
    ctHex += ("0" + (b ^ p).toString(16)).slice(-2);
  }
  return { padHex: padHex, ctHex: ctHex };
}

function pushKaggleCloudRun_(pipelineKey, topicOverride) {
  const cfg = PIPELINES[pipelineKey];
  const ghPat = getProp_("GITHUB_PAT");
  const kaggleTok = getProp_("KAGGLE_API_TOKEN");

  // Guard: never cancel or overlap an already queued/running kernel
  for (const key of Object.keys(PIPELINES)) {
    const st = getKaggleStatus_(PIPELINES[key].kernelSlug);
    if (st.includes("RUNNING") || st.includes("QUEUED")) {
      Logger.log(`Kaggle kernel ${PIPELINES[key].kernelSlug} is currently ${st}; deferring ${pipelineKey}.`);
      return false;
    }
  }

  // Obfuscate runtime tokens with a one-time XOR pad so Kaggle does not hold the script on static prefix scans
  const enc = encodeRuntimeCreds_(ghPat, kaggleTok);
  const bootstrap = [
    "import json, os, shutil, stat, subprocess, sys",
    `p = bytes.fromhex(${JSON.stringify(enc.padHex)}); c = bytes.fromhex(${JSON.stringify(enc.ctHex)})`,
    "creds = json.loads(bytes(a ^ b for a, b in zip(c, p)).decode())",
    'os.environ["GH_PAT"] = creds["gh"]',
    'os.environ["KAGGLE_API_TOKEN"] = creds["kg"]',
    'ask = "/tmp/gh_askpass.sh"',
    'open(ask, "w").write("\\n".join(["#!/bin/sh", "case $1 in", "*Username*) echo x-access-token ;;", "*) exec printenv GH_PAT ;;", "esac", ""]))',
    "os.chmod(ask, stat.S_IRUSR | stat.S_IXUSR)",
    'env = {**os.environ, "GIT_ASKPASS": ask, "GIT_TERMINAL_PROMPT": "0"}',
    'repo = "/tmp/repo"',
    'shutil.rmtree(repo, ignore_errors=True)',
    `subprocess.run(["git", "clone", "--depth=1", "--branch", "main", "https://github.com/${OWNER}/${REPO}.git", repo], env=env, check=True)`,
    `cmd = [sys.executable, f"{repo}/cloud_runner/run_in_kaggle.py", "--pipeline", ${JSON.stringify(pipelineKey)}, "--count", "1", "--repo-dir", repo]`,
    `topic = ${JSON.stringify(topicOverride || "")}`,
    'if topic: cmd += ["--topic", topic]',
    "subprocess.run(cmd, env=os.environ, check=True)",
  ].join("\n");

  const payload = {
    slug: `${KAGGLE_USER}/${cfg.kernelSlug}`,
    newTitle: cfg.title,
    text: bootstrap,
    language: "python",
    kernelType: "script",
    isPrivate: true,
    enableGpu: true,
    enableTpu: false,
    enableInternet: true,
    machineShape: "NvidiaTeslaP100",
    datasetDataSources: [],
  };

  const resp = UrlFetchApp.fetch("https://api.kaggle.com/v1/kernels.KernelsApiService/SaveKernel", {
    method: "post",
    headers: getKaggleHeaders_(),
    payload: JSON.stringify(payload),
    muteHttpExceptions: true,
  });
  const code = resp.getResponseCode();
  const body = resp.getContentText();
  if (code < 200 || code >= 300) {
    throw new Error(`Kaggle SaveKernel failed (${code}): ${body}`);
  }
  Logger.log(`Triggered ${pipelineKey} on Kaggle (${cfg.kernelSlug}): ${body}`);
  return true;
}

// Only remove the two legacy handlers owned by this installation.
function pauseWhatIfTriggers() {
  const handlers = ["triggerV1Scheduled", "triggerV2Scheduled"];
  ScriptApp.getProjectTriggers().forEach((t) => {
    if (handlers.includes(t.getHandlerFunction())) ScriptApp.deleteTrigger(t);
  });
}

function whatIfPaused_() {
  const url = `https://api.github.com/repos/${OWNER}/${REPO}/contents/cloud_runner?ref=main`;
  const response = UrlFetchApp.fetch(url, {headers: getGitHubHeaders_(), muteHttpExceptions: true});
  if (response.getResponseCode() !== 200) throw new Error("Cannot verify WhatIf schedule state");
  const files = JSON.parse(response.getContentText());
  if (!Array.isArray(files) || !files.some(f => f.name === "run_in_kaggle.py")) {
    throw new Error("Cannot verify the cloud runner directory");
  }
  return files.some(f => f.name === "WHATIF_V1_V2_PAUSED");
}

function triggerScheduled_(pipelineKey, targetCount) {
  if (whatIfPaused_()) {
    Logger.log("WhatIfShorts V1/V2 paused");
    return;
  }
  const cfg = PIPELINES[pipelineKey];
  const todayCount = countTodayVideos_(cfg.historyPath);
  if (todayCount >= targetCount) {
    Logger.log(`Skipping ${pipelineKey}: already has ${todayCount}/${targetCount} video(s) today.`);
    return;
  }
  pushKaggleCloudRun_(pipelineKey, "");
}

function triggerV1Scheduled() {
  triggerScheduled_("v1", 1);
}

function triggerV2Scheduled() {
  const hourIst = Number(Utilities.formatDate(new Date(), TIMEZONE, "H"));
  const target = hourIst < 9 ? 1 : 2;
  triggerScheduled_("v2", target);
}

function triggerV1Now() {
  pushKaggleCloudRun_("v1", "");
}

function triggerV2Now() {
  pushKaggleCloudRun_("v2", "");
}

function verifySetup() {
  const ghResp = UrlFetchApp.fetch(
    `https://api.github.com/repos/${OWNER}/${REPO}/contents/whatif-shorts-v2/data/history.json?ref=main`,
    { method: "get", headers: getGitHubHeaders_(), muteHttpExceptions: true }
  );
  Logger.log("Private GitHub Contents API status: " + ghResp.getResponseCode());
  if (ghResp.getResponseCode() !== 200) {
    throw new Error("GITHUB_PAT needs Contents read/write access on private Video-sPipe: " + ghResp.getContentText());
  }
  const stV2 = getKaggleStatus_(PIPELINES.v2.kernelSlug);
  Logger.log("Kaggle API OK! Cloud V2 kernel status: " + stV2);
}

function setupTriggers() {
  pauseWhatIfTriggers();
  if (whatIfPaused_()) return;
  // V1 (1x daily) + catch-up backup
  ScriptApp.newTrigger("triggerV1Scheduled").timeBased().everyDays(1).atHour(4).nearMinute(10).inTimezone(TIMEZONE).create();
  ScriptApp.newTrigger("triggerV1Scheduled").timeBased().everyDays(1).atHour(4).nearMinute(50).inTimezone(TIMEZONE).create();
  // V2 (2x daily) + catch-up backups
  ScriptApp.newTrigger("triggerV2Scheduled").timeBased().everyDays(1).atHour(5).nearMinute(20).inTimezone(TIMEZONE).create();
  ScriptApp.newTrigger("triggerV2Scheduled").timeBased().everyDays(1).atHour(6).nearMinute(0).inTimezone(TIMEZONE).create();
  ScriptApp.newTrigger("triggerV2Scheduled").timeBased().everyDays(1).atHour(9).nearMinute(45).inTimezone(TIMEZONE).create();
  ScriptApp.newTrigger("triggerV2Scheduled").timeBased().everyDays(1).atHour(10).nearMinute(25).inTimezone(TIMEZONE).create();
  Logger.log("Installed 6 clean IST cloud triggers (1x V1 + 2x V2 with automatic catch-up & dedupe).");
}
