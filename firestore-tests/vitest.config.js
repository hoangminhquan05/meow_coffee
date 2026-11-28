import { defineConfig } from 'vitest/config';

// Mọi test dùng chung 1 emulator: chạy tuần tự, cho thời gian chờ dài hơn.
export default defineConfig({
  test: {
    fileParallelism: false,
    testTimeout: 20000,
    hookTimeout: 30000,
  },
});
