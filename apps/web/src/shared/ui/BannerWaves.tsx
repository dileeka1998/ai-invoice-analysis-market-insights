export function BannerWaves() {
  return <svg className="banner-waves" viewBox="0 0 760 210" preserveAspectRatio="none" aria-hidden="true">
    {Array.from({ length: 19 }, (_, i) =>
      <path key={i} d={`M0 ${220 + i * 6} C310 ${215 - i * 11} 380 ${-120 + i * 18} 760 ${10 + i * 6}`} />)}
  </svg>;
}
