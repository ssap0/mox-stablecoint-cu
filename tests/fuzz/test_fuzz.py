from hypothesis.stateful import RuleBasedStateMachine, initialize, rule, invariant
from hypothesis import strategies as st, assume, settings, HealthCheck
from script.deploy_dsc import deploy_dsc
from script.deploy_dscengine import deploy_dscengine
from moccasin.config import get_active_network
from eth.constants import ZERO_ADDRESS
from eth_utils import to_wei
from boa.util.abi import Address
from boa.test.strategies import strategy
from boa import BoaError
import boa

from src.mocks import MockV3Aggregator

USERS_SIZE = 10
MAX_DEPOSIT_SIZE = to_wei(1000, "ether")
MAX_DSC_SIZE = to_wei(10, "ether")
LIQUIDATOR_COLLATORAL = to_wei(1000, "ether")
LIQUIDATOR_DSC = to_wei(10, "ether")
MIN_HEALTH_FACTOR = 1 * (10 ** 18)

class StableCoinFuzzer(RuleBasedStateMachine):
    def __init__(self):
        super().__init__()

    @initialize()
    def setup(self):
        self.dsc = deploy_dsc()
        self.dsce = deploy_dscengine(self.dsc)
        active_network = get_active_network()

        self.eth_usd = active_network.manifest_named("eth_usd_price_feed")
        self.btc_usd = active_network.manifest_named("btc_usd_price_feed")
        self.weth = active_network.manifest_named("weth")
        self.wbtc = active_network.manifest_named("wbtc")

        self.collaterals = [self.weth, self.wbtc]

        self.users = [(Address("0x" + ZERO_ADDRESS.hex()))]
        while Address("0x" + ZERO_ADDRESS.hex()) in self.users:
            self.users = [boa.env.generate_address() for _ in range(USERS_SIZE)]

        # set-up liquidator (the one that has DSC and A lot of collateral and cannot lose health)
        self.liquidator = boa.env.generate_address()
        
        with boa.env.prank(self.liquidator):
            for collateral in self.collaterals:
                collateral.mint_amount(LIQUIDATOR_COLLATORAL)
                collateral.approve(self.dsce.address, LIQUIDATOR_COLLATORAL)
                self.dsce.deposit_collateral(collateral, LIQUIDATOR_COLLATORAL)

            # mint some dsc
            self.dsce.mint_dsc(LIQUIDATOR_DSC)

    @rule(
            collateral_seed=st.integers(max_value=1, min_value=0),
            user_seed=st.integers(max_value=USERS_SIZE-1, min_value=0),
            amount=strategy("uint256", min_value=1, max_value=MAX_DEPOSIT_SIZE) 
    )
    def deposit_and_mint(self, collateral_seed, user_seed, amount):
        collateral = self.collaterals[collateral_seed]
        user = self.users[user_seed]

        with boa.env.prank(user):
            collateral.mint_amount(amount)
            collateral.approve(self.dsce.address, amount)
            self.dsce.deposit_collateral(collateral, amount)
    
    @rule(
            collateral_seed=st.integers(max_value=1, min_value=0),
            user_seed=st.integers(max_value=USERS_SIZE-1, min_value=0),
            percentage=st.integers(max_value=100, min_value=0)
    )
    def redeem_collateral(self, collateral_seed, user_seed, percentage):
        collateral = self.collaterals[collateral_seed]
        user = self.users[user_seed]
        max_reemdable = self.dsce.user_to_token_to_amount_deposited(user, collateral)
        to_redeem = (max_reemdable * percentage) // 100
        assume(to_redeem > 0)

        with boa.env.prank(user):
            try:
                self.dsce.redeem_collateral(collateral, to_redeem)
            except BoaError as e: 
                if "DSCEngine: Health Factor Broken" in str(e.stack_trace[0].vm_error):
                    # redeeming collateral with dsc causing bad health
                    dsc_to_redeeem = self.dsce._get_usd_value(collateral, int(to_redeem / 2))
                    self.dsce.redeem_for_dsc(collateral, to_redeem, dsc_to_redeeem)

        
    @rule(
            collateral_seed=st.integers(max_value=1, min_value=0),
            user_seed=st.integers(max_value=USERS_SIZE-1, min_value=0),
            amount=strategy("uint256", min_value=1, max_value=MAX_DSC_SIZE) 
    )
    def mint_dsc(self, user_seed, amount, collateral_seed):
        user = self.users[user_seed]

        with boa.env.prank(user):
            try:
                self.dsce.mint_dsc(amount)
            except BoaError as e: 
                if "DSCEngine: Health Factor Broken" in str(e.stack_trace[0].vm_error):
                    collateral = self.collaterals[collateral_seed]
                    collateral_amt = self.dsce.internal._get_token_amount_from_usd(
                        collateral.address, amount
                    )  + 1

                    collateral_amt = collateral_amt * 2
                    self.deposit_and_mint(collateral_seed, user_seed, collateral_amt)
                    self.dsce.mint_dsc(amount)
    
    @rule(
            collateral_seed=st.integers(max_value=1, min_value=0),
            percentage_new_price=st.floats(min_value=0.7, max_value=1.15)
    )
    def update_collateral_price(self, collateral_seed, percentage_new_price):
        collateral = self.collaterals[collateral_seed]
        price_feed = MockV3Aggregator.at(self.dsce.token_to_pricefeed(collateral.address))

        new_price = int(price_feed.latestAnswer() * percentage_new_price)
        price_feed.updateAnswer(new_price)

        # when update check for failure and liquidate if needed
        self._liquidate()

    @invariant()
    def protocal_more_value_than_supply(self):
        total_supply = self.dsc.totalSupply()
        total_weth = self.weth.balanceOf(self.dsce.address)
        toatal_btc = self.wbtc.balanceOf(self.dsce.address)

        weth_value = self.dsce.internal._get_usd_value(self.weth, total_weth)
        webtc_value = self.dsce.internal._get_usd_value(self.wbtc, toatal_btc)
        collateral_value = weth_value + webtc_value
        assert collateral_value >= total_supply

    def _liquidate(self):
        for user in self.users:
            if self.dsce.internal._health_factor(user) < MIN_HEALTH_FACTOR:
                print("Liquidating User")
                # calculate the dsc to liquidate
                user_dsc_value, user_usd_val = self.dsce.internal._get_account_info(user)
                debt_cover = int(user_dsc_value - (user_usd_val / 2))
                # from dsc calculate the weth or webtc to burn
                collateral = ""
                for token in self.collaterals:
                    user_token_value = self.dsce.user_to_token_to_amount_deposited(user, token)
                    token_value = self.dsce.internal._get_token_amount_from_usd(token, debt_cover)

                    if user_token_value >= token_value:
                        collateral = token

                # edge case if collateral is ""
                assume(collateral != "")

                with boa.env.prank(self.liquidator):
                    # assume liquidator has more than enough dsc
                    liquidator_dsc = self.dsce.user_to_dsc_minted(self.liquidator)
                    if liquidator_dsc < debt_cover:
                        amount = int(debt_cover - liquidator_dsc)
                        self.dsce.mint_dsc(amount)

                    health = self.dsce.internal._health_factor(user)
                    price_feed = MockV3Aggregator.at(self.dsce.token_to_pricefeed(self.weth.address))
                    weth_price = price_feed.latestAnswer()
                    price_feed = MockV3Aggregator.at(self.dsce.token_to_pricefeed(self.wbtc.address))
                    wbtc_price = price_feed.latestAnswer()
                    print(f"Collateral:{user_usd_val} to dsc:{user_dsc_value}")
                    print(f"health_user: {health} at price of {weth_price}:{wbtc_price}")
                    print(f"debt_cover: {debt_cover}")
                    self.dsc.approve(self.dsce, debt_cover)
                    self.dsce.liquidate(collateral, user, debt_cover)


stable_coin_fuzzer = StableCoinFuzzer.TestCase
stable_coin_fuzzer.settings = settings(max_examples=64, stateful_step_count=64, 
                                       suppress_health_check=[HealthCheck.too_slow])