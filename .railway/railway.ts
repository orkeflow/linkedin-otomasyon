import { defineRailway, project, service, volume } from "railway/iac";

export default defineRailway(() => {
  const linkedinWorkerVolume = volume("linkedin-worker-volume", { alerts: { usage: { "100": {}, "80": {}, "95": {} } }, allowOnlineResize: true, region: "iad", sizeMB: 500 });
  const linkedinWorker = service("linkedin-worker", {
    build: { buildEnvironment: "V3", builder: "DOCKERFILE" },
    deploy: { restartPolicyType: "ALWAYS", sleepApplication: false, requiredMountPath: "/data" },
    replicas: { "iad": 1 },
    volumeMounts: { "/data": linkedinWorkerVolume },
  });

  return project("linkedin-otomasyon", {
    variables: { managed: false },
    resources: [linkedinWorker, linkedinWorkerVolume],
  });
});
