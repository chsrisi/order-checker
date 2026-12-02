package com.bakingholic.orderchecker.ui

import com.bakingholic.orderchecker.api.model.MetaResponse
import com.bakingholic.orderchecker.core.en
import com.bakingholic.orderchecker.net.ApiException
import com.bakingholic.orderchecker.net.ServerError
import com.bakingholic.orderchecker.net.ServerUnreachableException
import com.bakingholic.orderchecker.net.UpgradeRequiredException
import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** Device info's language choice (T10.8, P-42, P-43). */
class LanguageChoiceTest {
    private val json = Json { ignoreUnknownKeys = true }

    private fun meta(features: String) = json.decodeFromString(
        MetaResponse.serializer(),
        """{"server_version":"0.7.0","api_version":"0.7.0","client_contract":{"min":1,"max":2},
            "app_env":"production","stock_location_mode":"multi","features":$features}""",
    )

    @Test
    fun theChoiceIsShownOnlyWhenTheServerStoresTheLanguage() {
        assertTrue(offersLanguageChoice(meta("""{"worker_language":true}""")))
        assertFalse(offersLanguageChoice(meta("""{}"""))) // an older server
        assertFalse(offersLanguageChoice(meta("""{"worker_language":false}""")))
        assertFalse(offersLanguageChoice(null)) // no /v2/meta yet
    }

    @Test
    fun aFailedSaveSaysWhy() {
        assertEquals(
            "Language not saved. Cannot connect to server. Please check your network connection.",
            languageSaveError(ServerUnreachableException()).en,
        )
        assertEquals("Language not saved. Internal error", languageSaveError(ApiException(500, "Internal error")).en)
        assertEquals(
            "Language not saved. Request failed (502).",
            languageSaveError(ApiException(502, null, ServerError(null))).en,
        )
        assertEquals("Language not saved.", languageSaveError(UpgradeRequiredException(7)).en)
    }
}
