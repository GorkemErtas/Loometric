import { defineRailway, preserve, project, service } from "railway/iac";

// No source declaration: upload the locally verified frozen bundles with railway up.
// Evaluating/typechecking this file performs no deployment.
export default defineRailway(() => {
  const web = service("loometric", {
    build: { builder: "DOCKERFILE", dockerfilePath: "Dockerfile" },
    replicas: 1,
    healthcheck: "/healthz",
    healthcheckTimeout: 60,
    env: {
      LOOMETRIC_PUBLIC_ORIGIN: preserve(),
      LOOMETRIC_DEMO_READS_PER_MINUTE: "120",
      LOOMETRIC_DEMO_WRITES_PER_MINUTE: "12",
      LOOMETRIC_DEMO_PREDICTIONS_PER_MINUTE: "6",
    },
    deploy: {
      restartPolicyType: "ON_FAILURE",
      restartPolicyMaxRetries: 3,
      sleepApplication: true,
      drainingSeconds: 30,
      limitOverride: { containers: { cpu: 1, memoryBytes: 3 * 1024 ** 3 } },
    },
  });
  return project("Loometric", { resources: [web] });
});
