<?php
/**
 * Plugin Name: Prime Five Real Home Timelines
 * Description: Before-and-after project timelines for Prime Five Homes. Add [prime_five_timelines] to any page or post.
 * Version: 1.0.0
 * Author: Prime Five Homes
 * License: GPL-2.0-or-later
 * Text Domain: prime-five-timelines
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

define( 'PFT_VERSION', '1.0.0' );

add_action( 'wp_enqueue_scripts', function () {
	$base = plugin_dir_url( __FILE__ ) . 'assets/';
	wp_register_style( 'pft-fonts', 'https://fonts.googleapis.com/css2?family=Gloock&family=Hanken+Grotesk:wght@400;500;600&display=swap', array(), null );
	wp_register_style( 'pft', $base . 'timelines.css', array( 'pft-fonts' ), PFT_VERSION );
	wp_register_script( 'pft', $base . 'timelines.js', array(), PFT_VERSION, true );
} );

/**
 * [prime_five_timelines hero="yes" cta="yes" cta_url="/contact/"]
 */
add_shortcode( 'prime_five_timelines', function ( $atts ) {
	$a = shortcode_atts(
		array(
			'hero'    => 'yes',
			'cta'     => 'yes',
			'cta_url' => home_url( '/contact/' ),
		),
		$atts,
		'prime_five_timelines'
	);

	wp_enqueue_style( 'pft' );
	wp_enqueue_script( 'pft' );

	$img = esc_url( plugin_dir_url( __FILE__ ) . 'assets/img/' );

	ob_start();
	?>
	<div class="pft" data-img="<?php echo $img; ?>">
		<?php if ( 'yes' === $a['hero'] ) : ?>
		<header class="pft-hero">
			<div class="pft-wipe" style="--x:55%">
				<img class="pft-new" src="<?php echo $img; ?>824-sycamore--new-street.jpg" alt="The finished 824 N Sycamore home at dusk: two-story white stucco, clay tile roof, black glass garage door">
				<img class="pft-old" src="<?php echo $img; ?>824-sycamore--old-street.jpg" alt="The original sage-green Spanish duplex at 824 N Sycamore">
				<span class="pft-tag pft-l">Old home</span><span class="pft-tag pft-r">New build</span>
				<div class="pft-bar"></div>
				<input type="range" min="0" max="100" value="55" aria-label="Drag to compare the old home and the new build at 824 N Sycamore">
				<div class="pft-knob" aria-hidden="true"></div>
			</div>
			<div class="pft-card">
				<h2 class="pft-h1">Real homes, from the lot up</h2>
				<p>Five Los Angeles projects, shown as they actually happened. Drag across the photo to rebuild 824 N Sycamore.</p>
			</div>
		</header>
		<?php endif; ?>

		<section class="pft-band pft-legend">
			<div class="pft-wrap">
				<div>
					<h2 class="pft-h2">Every photo says what it is</h2>
					<p>Most before-and-after pages blur the story. We label each picture by the stage it really shows, and we only line two photos up when they were taken from the same view.</p>
				</div>
				<ul class="pft-stages">
					<li><b>Old home</b><span>The house that stood on the site before we built. At Sycamore it was a different home on the same lot.</span></li>
					<li><b>Before remodel</b><span>The same house, before a full-scale remodel.</span></li>
					<li><b>Demolition</b><span>The old structure coming down. Not an intact before photo.</span></li>
					<li><b>Framing and construction</b><span>The new house mid-build.</span></li>
					<li><b>Finished</b><span>The completed home.</span></li>
				</ul>
			</div>
		</section>

		<div class="pft-projects"></div>

		<?php if ( 'yes' === $a['cta'] ) : ?>
		<section class="pft-band pft-cta">
			<div class="pft-wrap">
				<div>
					<h2 class="pft-h2">Planning a build or a remodel?</h2>
					<p>Tell us about the lot or the house. We'll walk you through how a project like these would run.</p>
				</div>
				<a class="pft-btn" href="<?php echo esc_url( $a['cta_url'] ); ?>">Book a consultation</a>
			</div>
		</section>
		<?php endif; ?>
	</div>
	<?php
	return ob_get_clean();
} );
