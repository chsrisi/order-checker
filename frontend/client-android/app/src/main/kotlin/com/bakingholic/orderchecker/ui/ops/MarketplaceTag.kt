package com.bakingholic.orderchecker.ui.ops

import androidx.compose.foundation.border
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.bakingholic.orderchecker.ops.marketplaceMark

/** The marketplace an order is from (T18.10): its name, outlined in its colour. */
@Composable
fun MarketplaceTag(platform: String?, modifier: Modifier = Modifier) {
    val mark = marketplaceMark(platform) ?: return
    val color = Color(mark.color)
    Text(
        mark.name,
        color = color,
        fontWeight = FontWeight.SemiBold,
        style = MaterialTheme.typography.labelSmall,
        modifier = modifier
            .testTag("marketplace_$platform")
            .border(1.dp, color, RoundedCornerShape(4.dp))
            .padding(horizontal = 6.dp, vertical = 2.dp),
    )
}
