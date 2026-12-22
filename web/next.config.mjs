export default {
  poweredByHeader: false,
  htmlLimitedBots: /.*/,
  images: {
    deviceSizes: [320, 400, 480, 540, 640, 720, 800, 960],
    imageSizes: [],
    localPatterns: [{ pathname: '/stock/**', search: '' }],
  },
  experimental: { cpus: 1, imgOptConcurrency: 1 },
}
