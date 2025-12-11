from src import dsc_engine
import pytest
import boa
from eth.codecs.abi.exceptions import EncodeError
from tests.conftest import COLLATERAL_AMT, RANDOM_DSC_MINT_AMT
from eth_utils import to_wei


def test_revert_if_token_lengths_is_different(
        dsc, weth, wbtc, eth_usd, btc_usd
):
    with pytest.raises(EncodeError):
        dsc_engine.deploy(
            [weth, wbtc, wbtc], [eth_usd, btc_usd], dsc
        )

#--------------------------------------------------------------------------------------
#              deposit_collateral 
#--------------------------------------------------------------------------------------

def test_revert_if_collateral_zero(some_user, weth, dsc_engine):
    with boa.env.prank(some_user):
        weth.approve(dsc_engine, COLLATERAL_AMT)
        with boa.reverts("DSCEngine: Needs More than Zero"):
            dsc_engine.deposit_collateral(weth, 0)

def test_revert_if_wrong_collateral_address(some_user, dsc_engine):
    with boa.env.prank(some_user):
        with boa.reverts():
            dsc_engine.deposit_collateral(some_user, 0)

def test_deposit_collateral(some_user, weth, dsc_engine):
    with boa.env.prank(some_user):
        weth.approve(dsc_engine, COLLATERAL_AMT)
        dsc_engine.deposit_collateral(weth, COLLATERAL_AMT)
        assert dsc_engine.user_to_token_to_amount_deposited(some_user, weth) == COLLATERAL_AMT

#--------------------------------------------------------------------------------------
#              mint_dsc 
#--------------------------------------------------------------------------------------

def test_revert_if_mint_zero_dsc(some_user, dsc_engine):
    with boa.env.prank(some_user):
        with boa.reverts("DSCEngine: Needs More than Zero"):
            dsc_engine.mint_dsc(0)

def test_revert_if_mint_poor_health(some_user, dsc_engine):
    with boa.env.prank(some_user):
        with boa.reverts():
            dsc_engine.mint_dsc(RANDOM_DSC_MINT_AMT)

def test_mint_dsc_weth(some_user, weth, wbtc, dsc_engine):
    with boa.env.prank(some_user):
        weth.approve(dsc_engine, COLLATERAL_AMT)
        wbtc.approve(dsc_engine, COLLATERAL_AMT)
        dsc_engine.deposit_collateral(weth, COLLATERAL_AMT)
        dsc_engine.deposit_collateral(wbtc, COLLATERAL_AMT)
        dsc_engine.mint_dsc(RANDOM_DSC_MINT_AMT)
        assert dsc_engine.user_to_dsc_minted(some_user) == RANDOM_DSC_MINT_AMT

#--------------------------------------------------------------------------------------
#              deposit_and_mint 
#--------------------------------------------------------------------------------------

def test_deposit_and_mint(some_user, weth, dsc_engine):
    with boa.env.prank(some_user):
        weth.approve(dsc_engine, COLLATERAL_AMT)
        dsc_engine.deposit_and_mint_dsc(weth, COLLATERAL_AMT, RANDOM_DSC_MINT_AMT)
    assert dsc_engine.user_to_dsc_minted(some_user) == RANDOM_DSC_MINT_AMT

#--------------------------------------------------------------------------------------
#              redeem_for_collateral
#--------------------------------------------------------------------------------------

def test_revert_if_redeem_cause_bad_health(some_user, weth, deposit_weth_and_minted_dsce):
     with boa.env.prank(some_user):
        with boa.reverts():
            deposit_weth_and_minted_dsce.redeem_collateral(weth, COLLATERAL_AMT)

def test_redeem_collateral(some_user, weth, dsc_engine):
    with boa.env.prank(some_user):
        weth.approve(dsc_engine, COLLATERAL_AMT)
        dsc_engine.deposit_collateral(weth, COLLATERAL_AMT)
        dsc_engine.redeem_collateral(weth, COLLATERAL_AMT)
        assert dsc_engine.user_to_token_to_amount_deposited(some_user, weth) == 0

#--------------------------------------------------------------------------------------
#              redeem_for_dsc 
#--------------------------------------------------------------------------------------

def test_revert_if_redeem_for_dsc_bad_health(some_user, weth, deposit_weth_and_minted_dsce):
    with boa.env.prank(some_user):
        with boa.reverts():
            deposit_weth_and_minted_dsce.redeem_for_dsc(weth, COLLATERAL_AMT, 0)

def test_redeem_for_dsc(some_user, weth, deposit_weth_and_minted_dsce, dsc):
    with boa.env.prank(some_user):
        dsc.approve(deposit_weth_and_minted_dsce.address, RANDOM_DSC_MINT_AMT)
        deposit_weth_and_minted_dsce.redeem_for_dsc(weth, RANDOM_DSC_MINT_AMT, RANDOM_DSC_MINT_AMT)

    assert deposit_weth_and_minted_dsce.user_to_dsc_minted(some_user) == 0
    assert deposit_weth_and_minted_dsce.user_to_token_to_amount_deposited(some_user, weth) == COLLATERAL_AMT - RANDOM_DSC_MINT_AMT

#--------------------------------------------------------------------------------------
#              burn_dsc 
#--------------------------------------------------------------------------------------
def test_revert_if_burn_more_than_own(some_user, deposit_weth_and_minted_dsce, dsc):
    with boa.env.prank(some_user):
        dsc.approve(deposit_weth_and_minted_dsce.address, RANDOM_DSC_MINT_AMT)
        with boa.reverts():
            deposit_weth_and_minted_dsce.burn_dsc(COLLATERAL_AMT)


def test_burn_dsc(some_user, deposit_weth_and_minted_dsce, dsc):
    with boa.env.prank(some_user):
        dsc.approve(deposit_weth_and_minted_dsce.address, RANDOM_DSC_MINT_AMT)
        deposit_weth_and_minted_dsce.burn_dsc(RANDOM_DSC_MINT_AMT)
    
    assert deposit_weth_and_minted_dsce.user_to_dsc_minted(some_user) == 0

#--------------------------------------------------------------------------------------
#              liquidate 
#--------------------------------------------------------------------------------------

def test_revert_if_debt_zero(some_user, liquidated, weth, deposit_weth_and_minted_dsce):
    with boa.env.prank(some_user):
        with boa.reverts("DSCEngine: Needs More than Zero"):
            deposit_weth_and_minted_dsce.liquidate(weth, liquidated, 0)

def test_revert_if_healthy(some_user, liquidated, weth, deposit_weth_and_minted_dsce):
    # setup liquidated for bad health
    with boa.env.prank(liquidated):
        with boa.reverts("DSCEngine: Health is good"):
            deposit_weth_and_minted_dsce.liquidate(weth, some_user, RANDOM_DSC_MINT_AMT)
    

def test_revert_if_no_health_change(some_user, liquidated, weth, deposit_weth_and_minted_dsce, eth_usd, dsc):
    # setup liquidated for bad health
    with boa.env.prank(liquidated):
        weth.approve(deposit_weth_and_minted_dsce, COLLATERAL_AMT)
        deposit_weth_and_minted_dsce.deposit_and_mint_dsc(weth, COLLATERAL_AMT, RANDOM_DSC_MINT_AMT * 100)
        # change price
        eth_price = 18 * 10**8  # 1 ETH = $18
        eth_usd.updateAnswer(eth_price)

    # health checks
    with boa.env.prank(some_user):
        debt_cover = to_wei(1, "wei")
        with boa.reverts("DSCEngine: Health factor did not improve"):
            dsc.approve(deposit_weth_and_minted_dsce, debt_cover)
            deposit_weth_and_minted_dsce.liquidate(weth, liquidated, debt_cover)
   

def test_revert_if_own_health_bad(some_user, liquidated, wbtc, weth, deposit_weth_and_minted_dsce, btc_usd, eth_usd, dsc):
    # setup liquidated for bad health
    with boa.env.prank(liquidated):
        wbtc.approve(deposit_weth_and_minted_dsce, COLLATERAL_AMT)
        deposit_weth_and_minted_dsce.deposit_and_mint_dsc(wbtc, COLLATERAL_AMT, RANDOM_DSC_MINT_AMT * 100)
        # change price
        btc_price = 18 * 10**8  # 1 ETH = $18
        btc_usd.updateAnswer(btc_price)
        eth_price = 1
        eth_usd.updateAnswer(eth_price)

    # health checks
    with boa.env.prank(some_user):
        debt_cover = to_wei(1, "gwei")
        with boa.reverts("DSCEngine: Health Factor Broken"):
            dsc.approve(deposit_weth_and_minted_dsce, debt_cover)
            deposit_weth_and_minted_dsce.liquidate(wbtc, liquidated, debt_cover)

def test_liquidate(some_user, liquidated, weth, deposit_weth_and_minted_dsce, eth_usd, dsc):
    # setup liquidated for bad health
    with boa.env.prank(liquidated):
        weth.approve(deposit_weth_and_minted_dsce, COLLATERAL_AMT)
        deposit_weth_and_minted_dsce.deposit_and_mint_dsc(weth, COLLATERAL_AMT, RANDOM_DSC_MINT_AMT * 100)
        # change price
        eth_price = 18 * 10**8  # 1 ETH = $18
        eth_usd.updateAnswer(eth_price)

    # health checks
    with boa.env.prank(some_user):
        debt_cover = to_wei(1, "ether")
        dsc.approve(deposit_weth_and_minted_dsce, debt_cover)
        deposit_weth_and_minted_dsce.liquidate(weth, liquidated, debt_cover)

    # assert
    assert weth.balanceOf(some_user) > 0