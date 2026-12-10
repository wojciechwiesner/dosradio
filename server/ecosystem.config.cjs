// PM2 processes for DOS Radio on borg.tools. Secrets: /home/vizi/apps/dosradio-api/.env (chmod 600).
// The recorder runs as its own process so parallel Lyria sessions cannot stall listener HTTP requests.
// It is only started when .env has DOSRADIO_RECORDER_MODE=external (then the API skips its built-in loop);
// DOSRADIO_RECORDER_SESSIONS sets how many sessions it holds.
module.exports = {
  apps: [
    {
      name: 'dosradio-api',
      cwd: '/home/vizi/apps/dosradio-api',
      script: './start.sh',
      interpreter: 'bash',
      max_memory_restart: '400M',
      autorestart: true,
    },
    {
      name: 'dosradio-recorder',
      cwd: '/home/vizi/apps/dosradio-api',
      script: './start-recorder.sh',
      interpreter: 'bash',
      max_memory_restart: '1G',
      autorestart: true,
      restart_delay: 5000,
    },
  ],
};
